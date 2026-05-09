/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { GraphModel, SEP, SEQUENTIAL_TYPES } from "@web/views/graph/graph_model";
import { computeReportMeasures } from "@web/views/utils";
import { Domain } from "@web/core/domain";

patch(GraphModel.prototype, {
    /**
     * Override _buildMetaData to initialize activeMeasures (array) alongside
     * the legacy singular metaData.measure. Context key graph_activeMeasures
     * is used to persist/restore the selection.
     */
    _buildMetaData(params) {
        const metaData = super._buildMetaData(params);

        // If params already supplies activeMeasures (from toggleMeasure / updateMetaData),
        // Object.assign inside super already put it on metaData — just normalise.
        if (!Array.isArray(metaData.activeMeasures)) {
            const contextMeasures = metaData.context?.graph_activeMeasures;
            if (Array.isArray(contextMeasures) && contextMeasures.length) {
                metaData.activeMeasures = contextMeasures;
            } else {
                // Seed from the singular measure (backward compat).
                metaData.activeMeasures = [metaData.measure];
            }
        }

        // Keep singular measure pointing to first active measure (used in several
        // renderer code paths that we do not patch).
        metaData.measure = metaData.activeMeasures[0];

        // Recompute the measures catalogue so all active measures are included
        // (in addition to viewMeasures declared in the arch).
        metaData.measures = computeReportMeasures(metaData.fields, metaData.fieldAttrs, [
            ...(metaData.viewMeasures || []),
            ...metaData.activeMeasures,
        ]);

        return metaData;
    },

    /**
     * Override updateMetaData to:
     *  - accept activeMeasures array in params
     *  - normalise legacy "measure" param into activeMeasures
     */
    async updateMetaData(params) {
        // Normalise: if a single measure name arrives (legacy call from non-patched
        // code), wrap it as an array so the rest of the logic is uniform.
        if ("measure" in params && !("activeMeasures" in params)) {
            params = { ...params, activeMeasures: [params.measure] };
        }

        if ("activeMeasures" in params || "measure" in params) {
            const metaData = this._buildMetaData(params);
            await this._fetchDataPoints(metaData);
            this.useSampleModel = false;
        } else {
            await this.race.getCurrentProm();
            this.metaData = Object.assign({}, this.metaData, params);
            this._prepareData();
        }
        this.notify();
    },

    /**
     * Toggle a measure on/off. Never removes the last measure.
     * @param {string} fieldName
     */
    async toggleMeasure(fieldName) {
        const current = [...(this.metaData.activeMeasures || [this.metaData.measure])];
        const idx = current.indexOf(fieldName);
        let next;
        if (idx !== -1) {
            if (current.length <= 1) {
                return; // Cannot remove the last active measure.
            }
            next = current.filter((m) => m !== fieldName);
        } else {
            next = [...current, fieldName];
        }
        await this.updateMetaData({ activeMeasures: next });
    },

    /**
     * Override _loadDataPoints to fetch all active measures in one read_group
     * call and emit one dataPoint per (group × measure) with a measureName tag.
     */
    async _loadDataPoints(metaData) {
        const { activeMeasures, domains, fields, groupBy, resModel, cumulatedStart } = metaData;

        // ------------------------------------------------------------------
        // Build the list of measure specs sent to web_read_group.
        // Format: ["__count", "field_name:aggregator", ...]
        // ------------------------------------------------------------------
        const measureSpecs = ["__count"];
        for (const measure of activeMeasures) {
            if (measure === "__count") {
                continue;
            }
            let { aggregator, type } = fields[measure];
            if (type === "many2one") {
                aggregator = "count_distinct";
            }
            if (aggregator === undefined) {
                throw new Error(
                    `No aggregate function has been provided for the measure '${measure}'`
                );
            }
            measureSpecs.push(`${measure}:${aggregator}`);
        }

        // ------------------------------------------------------------------
        // Determine whether we need a "cumulatedStart" query (for line chart
        // cumulation from a specific date onwards).
        // ------------------------------------------------------------------
        const fieldName = groupBy[0]?.fieldName;
        const sequential_field =
            cumulatedStart && SEQUENTIAL_TYPES.includes(fields[fieldName]?.type)
                ? fieldName
                : null;
        const sequential_spec = sequential_field && groupBy[0].spec;

        // Numbering avoids ambiguity when many2one values share the same label.
        const numbering = {};

        const proms = domains.map(async (domain, originIndex) => {
            const data = await this.orm.webReadGroup(
                resModel,
                domain.arrayRepr,
                measureSpecs,
                groupBy.map((gb) => gb.spec),
                {
                    lazy: false,
                    context: { fill_temporal: true, ...this.searchParams.context },
                }
            );

            // Optional cumulatedStart query — same specs, restricted to dates
            // before the first group's start date, without the sequential field
            // in groupBy.
            let start = false;
            if (
                cumulatedStart &&
                sequential_field &&
                data.groups.length &&
                domain.arrayRepr.some(
                    (leaf) => leaf.length === 3 && leaf[0] == sequential_field
                )
            ) {
                const first_date = data.groups[0].__range[sequential_spec].from;
                const new_domain = Domain.combine(
                    [
                        new Domain([[sequential_field, "<", first_date]]),
                        Domain.removeDomainLeaves(domain.arrayRepr, [sequential_field]),
                    ],
                    "AND"
                ).toList();
                start = await this.orm.webReadGroup(
                    resModel,
                    new_domain,
                    measureSpecs,
                    groupBy
                        .filter((gb) => gb.fieldName !== sequential_field)
                        .map((gb) => gb.spec),
                    {
                        lazy: false,
                        context: { ...this.searchParams.context },
                    }
                );
            }

            // cumulatedStartValue keyed by group_id (rawValues JSON) then by measure name.
            const cumulatedStartValue = {};
            if (start) {
                for (const group of start.groups) {
                    const rawValues = [];
                    for (const gb of groupBy.filter((gb) => gb.fieldName !== sequential_field)) {
                        rawValues.push({ [gb.spec]: group[gb.spec] });
                    }
                    const group_id = JSON.stringify(rawValues);
                    cumulatedStartValue[group_id] = {};
                    for (const measure of activeMeasures) {
                        if (measure === "__count") {
                            cumulatedStartValue[group_id][measure] = group.__count || 0;
                        } else {
                            cumulatedStartValue[group_id][measure] = group[measure] || 0;
                        }
                    }
                }
            }

            const dataPoints = [];
            for (const group of data.groups) {
                const { __domain, __count } = group;
                const labels = [];
                const rawValues = [];
                for (const gb of groupBy) {
                    let label;
                    const val = group[gb.spec];
                    rawValues.push({ [gb.spec]: val });
                    const gbFieldName = gb.fieldName;
                    const { type } = fields[gbFieldName];
                    if (type === "boolean") {
                        label = `${val}`;
                    } else if (val === false) {
                        label = this._getDefaultFilterLabel(gb);
                    } else if (["many2many", "many2one"].includes(type)) {
                        const [id, name] = val;
                        const key = JSON.stringify([gbFieldName, name]);
                        if (!numbering[key]) {
                            numbering[key] = {};
                        }
                        const numbers = numbering[key];
                        if (!numbers[id]) {
                            numbers[id] = Object.keys(numbers).length + 1;
                        }
                        const num = numbers[id];
                        label = num === 1 ? name : `${name} (${num})`;
                    } else if (type === "selection") {
                        const selected = fields[gbFieldName].selection.find((s) => s[0] === val);
                        label = selected[1];
                    } else {
                        label = val;
                    }
                    labels.push(label);
                }

                const group_id = JSON.stringify(rawValues.slice(1));

                // Emit one dataPoint per active measure.
                for (const measure of activeMeasures) {
                    let value = measure === "__count" ? __count : group[measure];
                    if (value instanceof Array) {
                        // many2one used as measure — count as 1.
                        value = 1;
                    }
                    if (!Number.isInteger(value)) {
                        metaData.allIntegers = false;
                    }
                    dataPoints.push({
                        count: __count,
                        domain: __domain,
                        value,
                        labels,
                        originIndex,
                        measureName: measure,
                        identifier: JSON.stringify([...rawValues, measure]),
                        cumulatedStart: cumulatedStartValue[group_id]?.[measure] || 0,
                    });
                }
            }
            return dataPoints;
        });

        const promResults = await Promise.all(proms);
        return promResults.flat();
    },

    /**
     * Override _getDatasetLabel to incorporate measureName when multiple
     * measures are active, producing unique dataset keys per (measure × groupBy).
     */
    _getDatasetLabel(dataPoint) {
        const { activeMeasures, measure, measures, domains, mode } = this.metaData;
        const { labels, originIndex, measureName } = dataPoint;

        if (mode === "pie") {
            // Pie only uses first measure; dataset label = origin description.
            return domains[originIndex].description || "";
        }

        // Base label = secondary-to-last groupBy values joined (same as original).
        let datasetLabel = labels.slice(1).join(SEP);
        if (domains.length > 1) {
            datasetLabel =
                domains[originIndex].description + (datasetLabel ? SEP + datasetLabel : "");
        }

        const multiMeasure = Array.isArray(activeMeasures) && activeMeasures.length > 1;
        if (multiMeasure && measureName) {
            const measureString = measures[measureName]?.string || measureName;
            datasetLabel = datasetLabel ? measureString + SEP + datasetLabel : measureString;
        } else {
            // Single-measure fallback (same as original).
            const effectiveMeasure = measureName || measure;
            datasetLabel = datasetLabel || measures[effectiveMeasure]?.string || effectiveMeasure;
        }

        return datasetLabel;
    },

    /**
     * Override _getData to forward measureName from each dataPoint onto its
     * corresponding dataset object (needed by the renderer for color assignment).
     */
    _getData(dataPoints, forceUseAllDataPoints) {
        const result = super._getData(dataPoints, forceUseAllDataPoints);

        // Build a reverse map: datasetLabel → measureName, then annotate datasets.
        const labelToMeasure = {};
        for (const dp of dataPoints) {
            if (dp.measureName) {
                const label = this._getDatasetLabel(dp);
                if (!(label in labelToMeasure)) {
                    labelToMeasure[label] = dp.measureName;
                }
            }
        }
        for (const dataset of result.datasets) {
            if (dataset.label in labelToMeasure) {
                dataset.measureName = labelToMeasure[dataset.label];
            }
        }
        return result;
    },

    /**
     * Override _getProcessedDataPoints to filter pie-mode dataPoints to the
     * first active measure only (pie cannot meaningfully show multi-measure).
     */
    _getProcessedDataPoints() {
        const { mode, activeMeasures } = this.metaData;
        let processed = super._getProcessedDataPoints();
        if (mode === "pie" && Array.isArray(activeMeasures) && activeMeasures.length > 1) {
            const firstMeasure = activeMeasures[0];
            processed = processed.filter((dp) => dp.measureName === firstMeasure);
        }
        return processed;
    },

    /**
     * Override _getLineOverlayDataset to disable the overlay when multiple
     * measures are active (the overlay sums all stacked datasets and becomes
     * ambiguous across measures).
     */
    _getLineOverlayDataset() {
        const { activeMeasures } = this.metaData;
        if (Array.isArray(activeMeasures) && activeMeasures.length > 1) {
            return null;
        }
        return super._getLineOverlayDataset();
    },
});
