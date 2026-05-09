/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";
import { _t } from "@web/core/l10n/translation"


patch(OrderSummary.prototype, {

    async setup() {
        super.setup(...arguments);
        this.pos = usePos();
    },

    // @override
    _setValue(val) {
        super._setValue(val);
        if (val == "remove") {
            this.pos.bus.trigger('DISPLAY-PROMOTIONS');
        }
    },

    async setLinePrice(line, price) {
        if (!this.pos.config.pos_restrict_price_control_product) {
            await super.setLinePrice(line, price);
            return;
        }

        if (line.product_id.unlock_pos_price) {
            await super.setLinePrice(line, price);
            return;
        }

        this.dialog.add(AlertDialog, {
            title: _t("Access Denied"),
            body: _t(
                "This product's price is locked.\nYou are not allowed to change the price.\nYou can change the price only for products that have 'Unlock POS Price' enabled."
            ),
        });
    },

});
