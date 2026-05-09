/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { GraphController } from "@web/views/graph/graph_controller";

patch(GraphController.prototype, {
    /**
     * Override getContext to persist activeMeasures alongside the legacy
     * singular graph_measure key (for backward compat with existing favourites).
     */
    getContext() {
        const context = super.getContext();
        const { activeMeasures } = this.model.metaData;
        if (Array.isArray(activeMeasures)) {
            context.graph_activeMeasures = activeMeasures;
            // Keep graph_measure pointing to first active measure (legacy compat).
            context.graph_measure = activeMeasures[0];
        }
        return context;
    },
});
