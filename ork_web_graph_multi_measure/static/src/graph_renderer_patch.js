/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { GraphRenderer } from "@web/views/graph/graph_renderer";
import { getColor, lightenColor, darkenColor, getCustomColor } from "@web/core/colors/colors";
import { sortBy } from "@web/core/utils/arrays";
import { cookie } from "@web/core/browser/cookie";

const colorScheme = cookie.get("color_scheme");

patch(GraphRenderer.prototype, {
    /**
     * Returns a color for a dataset belonging to a particular measure and
     * groupBy combination.
     *
     * - Each measure gets a distinct base hue via getColor(measureIndex).
     * - When there are multiple groupBy sub-combinations for the same measure,
     *   lighter/darker variants of the base hue are used.
     *
     * @param {number} measureIndex  index of the measure in activeMeasures
     * @param {number} groupIndex    index within same-measure datasets
     * @param {number} totalGroups   total datasets sharing this measure
     * @returns {string} CSS color
     */
    _getMeasureColor(measureIndex, groupIndex, totalGroups) {
        const baseColor = getColor(measureIndex, colorScheme, "sm");
        if (totalGroups <= 1) {
            return baseColor;
        }
        // Spread from light to dark across the groupBy sub-combinations.
        // factor 0 → lightest, factor 1 → darkest
        const factor = groupIndex / Math.max(totalGroups - 1, 1);
        if (factor < 0.5) {
            // Lighten for earlier groups
            return lightenColor(baseColor, 0.4 - factor * 0.4);
        } else {
            // Darken for later groups
            return darkenColor(baseColor, (factor - 0.5) * 0.4);
        }
    },

    /**
     * Build a map of { measureName → [dataset, ...] } preserving the order
     * datasets appear in the array.
     */
    _groupDatasetsByMeasure(datasets, activeMeasures) {
        const measureDatasets = {};
        for (const m of activeMeasures) {
            measureDatasets[m] = [];
        }
        for (const dataset of datasets) {
            const m = dataset.measureName || activeMeasures[0];
            if (measureDatasets[m]) {
                measureDatasets[m].push(dataset);
            } else {
                measureDatasets[m] = [dataset];
            }
        }
        return measureDatasets;
    },

    /**
     * Override getBarChartData to apply measure-aware coloring when multiple
     * measures are active.
     */
    getBarChartData() {
        const { activeMeasures, domains, stacked } = this.model.metaData;
        const multiMeasure = Array.isArray(activeMeasures) && activeMeasures.length > 1;

        if (!multiMeasure) {
            return super.getBarChartData();
        }

        const { data, lineOverlayDataset } = this.model;
        const measureDatasets = this._groupDatasetsByMeasure(data.datasets, activeMeasures);

        for (let mIdx = 0; mIdx < activeMeasures.length; mIdx++) {
            const measure = activeMeasures[mIdx];
            const mDatasets = measureDatasets[measure] || [];
            for (let gIdx = 0; gIdx < mDatasets.length; gIdx++) {
                const dataset = mDatasets[gIdx];
                dataset.backgroundColor = this._getMeasureColor(mIdx, gIdx, mDatasets.length);
                dataset.borderRadius = 4;
                if (stacked) {
                    // Stack datasets of the same measure together; measures
                    // appear side by side (grouped-stacked layout).
                    const originDesc = domains[dataset.originIndex]?.description || "";
                    dataset.stack = `m${mIdx}_${originDesc}`;
                }
            }
        }

        // lineOverlayDataset is null when multi-measure (see model patch),
        // but handle gracefully just in case.
        if (lineOverlayDataset) {
            Object.assign(lineOverlayDataset, {
                type: "line",
                order: -1,
                tension: 0,
                fill: false,
                pointHitRadius: 20,
                pointRadius: 5,
                pointHoverRadius: 10,
                backgroundColor: getCustomColor(colorScheme, "#343a40", "#e9ecef"),
                borderColor: getCustomColor(colorScheme, "rgba(0,0,0,.3)", "rgba(255,255,255,.5)"),
                borderWidth: 2,
                lineWidth: 3,
            });
            return { ...data, datasets: [...data.datasets, lineOverlayDataset] };
        }

        return data;
    },

    /**
     * Override getLineChartData to apply measure-aware coloring when multiple
     * measures are active.
     */
    getLineChartData() {
        const { activeMeasures, cumulated } = this.model.metaData;
        const multiMeasure = Array.isArray(activeMeasures) && activeMeasures.length > 1;

        if (!multiMeasure) {
            return super.getLineChartData();
        }

        const data = this.model.data;
        const measureDatasets = this._groupDatasetsByMeasure(data.datasets, activeMeasures);

        for (let mIdx = 0; mIdx < activeMeasures.length; mIdx++) {
            const measure = activeMeasures[mIdx];
            const mDatasets = measureDatasets[measure] || [];
            for (let gIdx = 0; gIdx < mDatasets.length; gIdx++) {
                const dataset = mDatasets[gIdx];
                const color = this._getMeasureColor(mIdx, gIdx, mDatasets.length);
                dataset.borderColor = color;
                dataset.backgroundColor = color;
                dataset.cubicInterpolationMode = "monotone";
                dataset.borderWidth = 2;
                dataset.hoverBackgroundColor = color;
                dataset.pointRadius = 3;
                dataset.pointHoverRadius = 6;
                dataset.pointBackgroundColor = color;

                if (cumulated) {
                    let accumulator = dataset.cumulatedStart || 0;
                    dataset.data = dataset.data.map((value) => {
                        accumulator += value;
                        return accumulator;
                    });
                }
                if (data.labels.length === 1) {
                    dataset.data.unshift(undefined);
                    dataset.trueLabels.unshift(undefined);
                    dataset.domains.unshift(undefined);
                }
            }
        }

        data.labels = data.labels.length > 1 ? data.labels : ["", ...data.labels, ""];
        return data;
    },

    /**
     * Override getScaleOptions to show a comma-joined Y-axis title when
     * multiple measures are active.
     */
    getScaleOptions() {
        const scaleOptions = super.getScaleOptions();
        const { activeMeasures, measures, mode } = this.model.metaData;
        const multiMeasure = Array.isArray(activeMeasures) && activeMeasures.length > 1;

        if (!multiMeasure || mode === "pie") {
            return scaleOptions;
        }

        // Replace Y-axis title with comma-joined measure names.
        const yTitle = activeMeasures.map((m) => measures[m]?.string || m).join(", ");
        if (scaleOptions.y) {
            scaleOptions.y.title = {
                ...scaleOptions.y.title,
                text: yTitle,
            };
            // Use first active measure's widget for tick formatting.
            const firstMeasure = activeMeasures[0];
            const firstWidget = this.model.metaData.fieldAttrs[firstMeasure]?.widget;
            scaleOptions.y.ticks = {
                ...scaleOptions.y.ticks,
                callback: (value) => this.formatValue(value, false, firstWidget),
            };
        }

        return scaleOptions;
    },

    /**
     * Override customTooltip to display the comma-joined measure names in the
     * tooltip header when multiple measures are active.
     */
    customTooltip(data, metaData, context) {
        const { activeMeasures, measures } = metaData;
        const multiMeasure = Array.isArray(activeMeasures) && activeMeasures.length > 1;

        if (!multiMeasure) {
            return super.customTooltip(data, metaData, context);
        }

        // Build a patched metaData where the singular `measure` string is the
        // joined multi-measure label. The tooltip template uses measures[measure].string,
        // so we inject a synthetic entry.
        const measureLabel = activeMeasures.map((m) => measures[m]?.string || m).join(", ");
        const MULTI = "__multi_measure__";
        const patchedMetaData = {
            ...metaData,
            measure: MULTI,
            measures: {
                ...metaData.measures,
                [MULTI]: { string: measureLabel },
            },
        };

        return super.customTooltip(data, patchedMetaData, context);
    },

    /**
     * Override getTooltipItems to prefix each item's label with the measure
     * name when multiple measures are active, making it easy to distinguish
     * values from different measures in the same tooltip.
     */
    getTooltipItems(data, metaData, tooltipModel) {
        const { activeMeasures, measures, mode, groupBy, domains } = metaData;
        const multiMeasure = Array.isArray(activeMeasures) && activeMeasures.length > 1;

        if (!multiMeasure) {
            return super.getTooltipItems(data, metaData, tooltipModel);
        }

        if (mode === "pie") {
            return super.getTooltipItems(data, metaData, tooltipModel);
        }

        // Re-run from scratch (parallel to parent logic) so we can access
        // dataset.measureName for each dataPoint and prefix the measure name.
        const sortedDataPoints = sortBy(tooltipModel.dataPoints, "raw", "desc");
        const rebuiltItems = [];
        for (const item of sortedDataPoints) {
            const index = item.dataIndex;
            const dataset = data.datasets[item.datasetIndex] || this.model.lineOverlayDataset;
            const measureName = dataset.measureName || activeMeasures[0];
            const measureStr = measures[measureName]?.string || measureName;

            let label = dataset.trueLabels[index];
            let value = dataset.data[index];
            const measureWidget = metaData.fieldAttrs[measureName]?.widget;
            value = this.formatValue(value, metaData.allIntegers, measureWidget);

            // Incorporate groupBy / domain suffix (same as original non-pie branch).
            if (groupBy.length > 1 || domains.length > 1) {
                label = `${label} / ${dataset.label}`;
            }

            // Prefix the measure name so the user knows which measure each row belongs to.
            label = `${measureStr}: ${label}`;

            const boxColor = mode === "bar" ? dataset.backgroundColor : dataset.borderColor;
            rebuiltItems.push({ label, value, boxColor });
        }
        return rebuiltItems;
    },

    /**
     * Override onMeasureSelected to call toggleMeasure instead of replacing
     * the single measure.
     */
    onMeasureSelected({ measure }) {
        this.model.toggleMeasure(measure);
    },
});
