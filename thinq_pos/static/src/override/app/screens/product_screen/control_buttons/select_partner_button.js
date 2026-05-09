/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { makeAwaitable } from "@point_of_sale/app/store/make_awaitable_dialog";
import { useService, useBus } from "@web/core/utils/hooks";
import { useState } from "@odoo/owl";
import { SelectPartnerButton } from "@point_of_sale/app/screens/product_screen/control_buttons/select_partner_button/select_partner_button";
import { SelectionPopup } from "@point_of_sale/app/utils/input_popups/selection_popup";
import { _t } from "@web/core/l10n/translation";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { NumberPopup } from "@point_of_sale/app/utils/input_popups/number_popup";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";


patch(SelectPartnerButton.prototype, {

    setup() {
        super.setup(...arguments);
        this.pos = usePos();
        this.notification = useService("notification");
        this.dialogService = useService("dialog");
        this.state = useState({
            promotions: this.pos.displayPromotions()
        });
        let self = this;
        useBus(this.pos.bus, 'DISPLAY-PROMOTIONS', function () {
            self.displayPromotions();
        });
    },

    async clickRewards(selectedReward) {
    const order = this.pos.get_order();
    const reward = selectedReward.reward;

    const isPointReward =
        reward.program_id.program_type === "loyalty";

    // =========================
    // 🔹 NON-LOYALTY → langsung apply
    // =========================
    if (!isPointReward) {
        this._applyReward(
            reward,
            selectedReward.coupon_id,
            1
        );

        this.pos.bus.trigger("DISPLAY-PROMOTIONS");
        return;
    }

    // =========================
    // 🔥 LOYALTY → NUMBER POPUP
    // =========================
    this.dialogService.add(NumberPopup, {
        title: _t("Enter Quantity"),
        startingValue: 1,

        getPayload: (qty) => {
            const quantity = Math.max(1, parseInt(qty) || 1);

            // 🔒 VALIDASI POINT
            const availablePoints =
                order._getRealCouponPoints(selectedReward.coupon_id);

            const requiredPoints =
                reward.required_points * quantity;

            if (availablePoints < requiredPoints) {
                this.dialogService.add(AlertDialog, {
                    title: _t("Not enough points"),
                    body: _t("Insufficient points"),
                });
                return;
            }

            // =========================
            // 🔥 APPLY
            // =========================
            this._applyReward(
                reward,
                selectedReward.coupon_id,
                quantity
            );

            this.pos.bus.trigger("DISPLAY-PROMOTIONS");
        },
    });
},

    /**
     * Applies the reward dengan validasi threshold dinamis
     */
    async _applyReward(reward, coupon_id, potentialQty) {
        const order = this.pos.get_order();

        if (reward.has_birthday_reward) {
            const partner = order.get_partner();
            
            // Ambil threshold dari program
            const program = reward.program_id;
            const minThreshold = program?.min_threshold_birthday || 2;
            const maxThreshold = program?.max_threshold_birthday || 2;

            // Validasi dengan threshold dinamis
            if (!order.isBirthdayWithinRange(partner?.birthday, minThreshold, maxThreshold)) {
                const age = order.getCustomerAge();
                this.notification.add(
                    _t(`Birthday reward (${age}% discount) is only valid within H-${minThreshold} to H+${maxThreshold} of your birthday.`),
                    { type: "warning" }
                );
                return false;
            }
        }
        order.uiState.disabledRewards.delete(reward.id);

        const args = {
            quantity: potentialQty || 1,
        };
        if (reward.reward_type === "product" && reward.multi_product) {
            const productsList = reward.reward_product_ids.map((product_id) => ({
                id: product_id.id,
                label: product_id.display_name,
                item: product_id,
            }));
            const selectedProduct = await makeAwaitable(this.pos.dialog, SelectionPopup, {
                title: _t("Please select a product for this reward"),
                list: productsList,
            });
            if (!selectedProduct) {
                return false;
            }
            args["product"] = selectedProduct;
        }
        if (
            (reward.reward_type == "product" && reward.program_id.applies_on !== "both") ||
            (reward.program_id.applies_on == "both" && potentialQty)
        ) {
            await this.pos.addLineToCurrentOrder(
                {
                    product_id: args["product"] || reward.reward_product_ids[0],
                    qty: potentialQty || 1,
                },
                {}
            );
            return true;
        } else {
            const beforeLines = order.get_orderlines();
            const result = order._applyReward(reward, coupon_id, args);

            if (result === true && potentialQty > 1) {
                const afterLines = order.get_orderlines();
                const newLines = afterLines.filter(line => !beforeLines.includes(line));
                newLines.forEach(line => {
                    if (line.is_reward_line) {
                        line._is_stackable = true;
                    }
                });
            }
            if (result !== true) {
                this.notification.add(result);
            }
            this.pos.updateRewards();
            return result;
        }
    },

    displayPromotions() {
        this.state.promotions = this.pos.displayPromotions();

        for (const reward of this.state.promotions) {
            if (reward.reward.has_birthday_reward) {
                const order = this.pos.get_order();
                const partner = order.get_partner();
                
                // Ambil threshold dari program
                const program = reward.reward.program_id;
                const minThreshold = program.min_threshold_birthday ?? 2;
                const maxThreshold = program.max_threshold_birthday ?? 2;

                // Validasi dengan threshold dinamis
                if (order.isBirthdayWithinRange(partner?.birthday, minThreshold, maxThreshold)) {
                    const alreadyApplied = order
                        .get_orderlines()
                        .some((line) => line.reward_id === reward.reward.id);

                    if (!alreadyApplied) {
                        this._applyReward(
                            reward.reward,
                            reward.coupon_id,
                            reward.potentialQty
                        );
                    }
                }
            }
        }
    },

});