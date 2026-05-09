import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { SelectionPopup } from "@point_of_sale/app/utils/input_popups/selection_popup";
import { NumberPopup } from "@point_of_sale/app/utils/input_popups/number_popup";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

patch(ControlButtons.prototype, {

    async _applyReward(reward, coupon_id, potentialQty) {
        const order = this.pos.get_order();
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
            const selectedProduct = await makeAwaitable(this.dialog, SelectionPopup, {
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
        }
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
    },

    async clickRewards() {
        if (!this.pos.get_order().get_partner()) {
            alert('Please select a Partner');
            await this.pos.selectPartner();
            return;
        }

        const rewards = this.getPotentialRewards();
        if (!rewards.length) return;

        let rewardsList = [];

        for (const key in rewards) {
            const reward = rewards[key];

            rewardsList.push({
                id: reward.reward.id,
                label: reward.reward.program_id.name,
                description: `Add "${reward.reward.description}"`,
                item: reward,
            });
        }

        this.dialog.add(SelectionPopup, {
            title: _t("Available rewards"),
            list: rewardsList,

            getPayload: (selectedReward) => {
                const reward = selectedReward.reward;
                const isPointReward = reward.program_id.program_type === 'loyalty';

                // 🔹 non-point normal
                if (!isPointReward) {
                    this._applyReward(reward, selectedReward.coupon_id, 1);
                    return;
                }

                // 🔥 point reward → qty
                this.dialog.add(NumberPopup, {
                    title: _t("Enter Quantity"),
                    startingValue: 1,

                    getPayload: async (qty) => {
                        const quantity = parseInt(qty) || 1;
                        const order = this.pos.get_order();

                        const availablePoints = order._getRealCouponPoints(selectedReward.coupon_id);
                        const requiredPoints = reward.required_points * quantity;

                        if (availablePoints < requiredPoints) {
                            this.dialog.add(AlertDialog, {
                                title: _t("Not enough points"),
                                body: _t("Insufficient points"),
                            });
                            return;
                        }

                        await this._applyReward(
                            reward,
                            selectedReward.coupon_id,
                            quantity,
                            {
                                quantity: quantity
                            }
                        );
                    },
                });
            },
        });
    },

    partnerBirthdayValid() {
        let partner = this.pos.get_order().get_partner();
        if (partner.birthday) {
            return this.isBirthdayWithin7Days(partner.birthday);
        }
        return false;
    },

    isBirthdayWithin7Days(birthdayStr) {
        const today = new Date();
        const currentYear = today.getFullYear();
        const [year, month, day] = birthdayStr.split('-').map(Number);
        let birthday = new Date(currentYear, month - 1, day);

        let diffDays = Math.floor((today - birthday) / (1000 * 60 * 60 * 24));

        if (diffDays <= 7 && diffDays >= 0) {
            return true;
        }
        return false;
    },

});
