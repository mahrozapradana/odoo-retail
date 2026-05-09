import { PosOrder } from "@point_of_sale/app/models/pos_order";
import { patch } from "@web/core/utils/patch";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { roundDecimals, roundPrecision } from "@web/core/utils/numbers";
import { _t } from "@web/core/l10n/translation";
import { compute_price_force_price_include } from "@point_of_sale/app/models/utils/tax_utils";
const { DateTime } = luxon;

patch(PosOrder.prototype, {

    getCustomerAge() {
        const partner = this.get_partner();
        if (!partner || !partner.birthday) return 0;
        
        const today = new Date();
        const [birthYear, birthMonth, birthDay] = partner.birthday.split('-').map(Number);
        
        let age = today.getFullYear() - birthYear;
        
        // Jika belum ulang tahun tahun ini, kurangi 1
        const currentMonth = today.getMonth() + 1;
        if (currentMonth < birthMonth) {
            age--;
        }
        
        return age;
    },

    /**
     * Check if today is within birthday range berdasarkan threshold program
     * @param {string} birthdayStr - Birthday in 'YYYY-MM-DD' format
     * @param {number} minThreshold - Days before birthday (H-X)
     * @param {number} maxThreshold - Days after birthday (H+X)
     * @returns {boolean}
     */
    isBirthdayWithinRange(birthdayStr, minThreshold = 2, maxThreshold = 2) {
        if (!birthdayStr) return false;

        const today = new Date();
        today.setHours(0, 0, 0, 0);
        
        const currentYear = today.getFullYear();
        const [year, month, day] = birthdayStr.split('-').map(Number);
        const birthday = new Date(currentYear, month - 1, day);
        birthday.setHours(0, 0, 0, 0);

        // Calculate difference in days
        const diffDays = Math.floor((today - birthday) / (1000 * 60 * 60 * 24));

        // Validasi: -minThreshold <= diffDays <= maxThreshold
        return diffDays >= -minThreshold && diffDays <= maxThreshold;
    },

    /**
     * Validasi birthday dengan threshold dari reward's program
     */
    partnerBirthdayValid(reward = null) {
        const partner = this.get_partner();
        if (!partner || !partner.birthday) {
            return false;
        }

        // Jika ada reward, ambil threshold dari program reward tersebut
        if (reward && reward.program_id) {
            const program = reward.program_id;
            const minThreshold = program.min_threshold_birthday ?? 2;
            const maxThreshold = program.max_threshold_birthday ?? 2;
            return this.isBirthdayWithinRange(partner.birthday, minThreshold, maxThreshold);
        }

        // Default untuk backward compatibility
        return this.isBirthdayWithinRange(partner.birthday, 2, 2);
    },

    // DEPRECATED - kept for backward compatibility
    isBirthdayWithin2Days(birthdayStr) {
        return this.isBirthdayWithinRange(birthdayStr, 2, 2);
    },

    isBirthdayWithin7Days(birthdayStr) {
        return this.isBirthdayWithinRange(birthdayStr, 0, 7);
    },

    // ------------------ NEW HELPERS (for per-unit logic & idempotency) ------------------
    _logDebug(...args) {
        // quick toggle: set false to disable
        const ENABLE_DEBUG = true;
        if (ENABLE_DEBUG) {
            // eslint-disable-next-line no-console
            console.debug("[POS LOYALTY DEBUG]", ...args);
        }
    },

    /**
     * Attempt to read minimum purchase value from reward object (support multiple property names)
     */
    _getRewardMinimumPurchase(reward) {
        if (!reward) return 0;
        // membaca nilai minimum purchase dari berbagai kemungkinan nama field
        return reward.minimum_purchase
            || reward.min_purchase
            || reward.minimum_purchase_amount
            || reward.minimum_purchase_value
            || 0;
    },

    /**
     * Detect whether reward adalah per unit paid
     * We try multiple possible flag names; if none found, assume false.
     */
    _isRewardPerUnitPaid(reward) {
        if (!reward) return false;
        return reward.grant_type === "per_unit_paid"
            || reward.grant_type === "per_unit"
            || reward.per_unit === true
            || reward.per_unit_paid === true
            || reward.grant_per_unit === true
            || reward.grant === "per_unit_paid";
    },

    /**
     * Check whether at least one order line meets per-unit minimum purchase
     * Uses line.getComboTotalPriceWithoutTax() when available to account for combos/taxes,
     * otherwise falls back to line.price_unit * line.qty.
     */
    _orderHasLineMeetingPerUnitMinimum(minPurchase) {
        if (!minPurchase || minPurchase <= 0) return true;

        for (const line of this.lines) {
            try {
                const unitPrice = line.price_unit || 0;

                // ONLY THIS RULE applies for per-unit paid:
                // Untuk menentukan apakah ada SATU line yang memenuhi harga per unit >= minimum
                if (unitPrice >= minPurchase) {
                    this._logDebug(
                        "Eligible per-unit line:",
                        line.product_id?.display_name,
                        "unitPrice", unitPrice,
                        ">= minPurchase", minPurchase
                    );
                    return true;
                }
            } catch (e) {
                this._logDebug("Error evaluating per-unit price:", e);
            }
        }
        return false;
    },

    _getRewardLineValuesDiscount(args) {
        const result = super._getRewardLineValuesDiscount(...arguments);

        if (!Array.isArray(result)) {
            return result;
        }

        const quantity = args?.quantity || 1;
        const isInitialApply = args?.price === null || args?.price === undefined;
        if (isInitialApply && quantity > 1) {
            result.forEach(line => {
                line.qty *= quantity;

                if (line.points_cost) {
                    line.points_cost *= quantity;
                }
            });
        }

        return result;
    },

    _getGlobalDiscountLines() {
        return this.get_orderlines().filter(
            (line) => line.reward_id && line.reward_id.is_global_discount && line.reward_id.program_id.program_type !== "loyalty"
        );
    },

    _updateRewardLines() {
        // OVERRIDE
        if (!this.lines.length) {
            return;
        }

        // 🔥 filter dari awal (AMAN)
        const rewardLines = this._get_reward_lines().filter(
            line => !line._is_stackable
        );

        if (!rewardLines.length) {
            return;
        }

        const productRewards = [];
        const otherRewards = [];
        const paymentRewards = [];

        for (const line of rewardLines) {
            const claimedReward = {
                reward: line.reward_id,
                coupon_id: line.coupon_id?.id,
                args: {
                    product: line._reward_product_id,
                    price: line.price_unit,
                    quantity: line.qty,
                    cost: line.points_cost,
                },
                reward_identifier_code: line.reward_identifier_code,
            };

            if (
                claimedReward.reward.program_id.program_type === "gift_card" ||
                claimedReward.reward.program_id.program_type === "ewallet"
            ) {
                paymentRewards.push(claimedReward);
            } else if (claimedReward.reward.reward_type === "product") {
                productRewards.push(claimedReward);
            } else if (
                !otherRewards.some(
                    (reward) =>
                        reward.reward_identifier_code === claimedReward.reward_identifier_code
                )
            ) {
                otherRewards.push(claimedReward);
            }

            // 🔥 aman karena stackable sudah difilter
            line.delete();
        }

        const allRewards = productRewards.concat(otherRewards).concat(paymentRewards);
        const allRewardsMerged = [];

        allRewards.forEach((reward) => {
            if (reward.reward.reward_type == "discount") {
                allRewardsMerged.push(reward);
            } else {
                const reward_index = allRewardsMerged.findIndex(
                    (item) =>
                        item.reward.id === reward.reward.id &&
                        item.args.price === reward.args.price
                );

                if (reward_index > -1) {
                    allRewardsMerged[reward_index].args.quantity += reward.args.quantity;
                    allRewardsMerged[reward_index].args.cost += reward.args.cost;
                } else {
                    allRewardsMerged.push(reward);
                }
            }
        });

        for (const claimedReward of allRewardsMerged) {

            if (
                !this._code_activated_coupon_ids.find(
                    (coupon) => coupon.id === claimedReward.coupon_id
                ) &&
                !this.uiState.couponPointChanges[claimedReward.coupon_id]
            ) {
                continue;
            }

            if (
                claimedReward.reward.program_id.program_type === "coupons" &&
                this.lines.find(
                    (rewardline) => rewardline.reward_id?.id === claimedReward.reward.id
                )
            ) {
                continue;
            }

            // 🔥 jangan hapus qty kalau stackable
            if (
                claimedReward.reward.reward_product_ids?.length === 1 &&
                allRewardsMerged.filter(
                    (reward) => reward.reward.program_id.id === claimedReward.reward.program_id.id
                ).length === 1 &&
                !claimedReward.args._is_stackable
            ) {
                delete claimedReward.args["quantity"];
            }

            this._applyReward(
                claimedReward.reward,
                claimedReward.coupon_id,
                claimedReward.args
            );
        }
    },

    _applyReward(reward, coupon_id, args) {
        try {
            const minPurchase = this._getRewardMinimumPurchase(reward);
            const isPerUnit = this._isRewardPerUnitPaid(reward);

            this._logDebug(
                "_applyReward called",
                reward && reward.id,
                "isPerUnit", isPerUnit,
                "minPurchase", minPurchase,
                "birthday?", reward?.has_birthday_reward
            );

            // 1. BIRTHDAY VALIDATION & DYNAMIC PERCENT LOGIC
            let isBirthdayReward = reward?.has_birthday_reward === true;

            if (isBirthdayReward) {
                const partner = this.get_partner();

                // Validate birthday customer & date range
                if (!partner || !this.partnerBirthdayValid(reward)) {
                    this._logDebug("Birthday reward rejected: partner invalid or date out of range");
                    return false;
                }

                // Hitung umur untuk dijadikan percent discount
                const age = this.getCustomerAge();

                // Inject discount dynamic
                args = args || {};
                args.birthday_discount_pct = age;

                // Modify reward temporary
                reward._backup_discount = reward.discount;
                reward._backup_discount_mode = reward.discount_mode;
                reward._backup_discount_applicability = reward.discount_applicability;

                reward.discount = age;
                reward.discount_mode = "percent";
                reward.discount_applicability = "order";

                this._logDebug("Birthday reward applied with dynamic %:", age);
            }

            // 2. PER-UNIT PAID MINIMUM PURCHASE CHECK
            if (isPerUnit && minPurchase > 0) {
                const eligible = this._orderHasLineMeetingPerUnitMinimum(minPurchase);
                if (!eligible) {
                    this._logDebug(
                        "Rejecting reward apply: no line meets per-unit minimum",
                        reward && reward.id
                    );
                    return false;
                }
            }

            // 3. ANTI-DUPLICATE SAFEGUARD FOR ANY REWARD TYPE
            const existingRewardLines = this.lines.filter(l => {
                try {
                    return l.is_reward_line &&
                        l.reward_id &&
                        (l.reward_id.id === reward.id || l.reward_id === reward.id);
                } catch {
                    return false;
                }
            });

            if (existingRewardLines.length > 0) {
                this._logDebug(
                    "Reward already applied → prevent duplicate",
                    reward && reward.id,
                    "existingCount", existingRewardLines.length
                );

                if (isBirthdayReward) {
                    this._updateBirthdayRewardDisplayName();
                }

                return true;
            }

        } catch (err) {
            this._logDebug("Error in combined safeguard logic:", err);
        }

        // 4. CALL ORIGINAL ODOO LOGIC (CREATE REWARD LINE)
        const result = super._applyReward(reward, coupon_id, args);

        // 5. POST-PROCESSING: UPDATE BIRTHDAY NAME
        if (reward?.has_birthday_reward && result) {
            this._updateBirthdayRewardDisplayName();
        }

        return result;
    },


    /**
     * Update display name untuk birthday reward lines
     */
    _updateBirthdayRewardDisplayName() {
        const partner = this.get_partner();
        if (!partner) return;

        const age = this.getCustomerAge();
        const customDisplayName = `${age}% on your order cause it's your birthday gift`;
        
        // Update semua reward lines yang birthday
        for (const line of this.lines) {
            if (line.is_reward_line && line.reward_id?.has_birthday_reward) {
                // Validasi apakah masih dalam range
                if (this.partnerBirthdayValid(line.reward_id)) {
                    line.product_id.display_name = customDisplayName;
                    // line.set_full_product_name may be available on orderline
                    if (typeof line.set_full_product_name === "function") {
                        line.set_full_product_name(customDisplayName);
                    }
                }
            }
        }
    },

    /**
     * Override: Calculate reward line values with birthday discount
     */
    _getRewardLineVals(reward, coupon_id, args = {}) {
        const lineVals = super._getRewardLineVals(reward, coupon_id, args);
        
        if (reward?.has_birthday_reward && args.birthday_discount_pct) {
            const partner = this.get_partner();
            
            if (partner && this.partnerBirthdayValid(reward)) {
                const discountPct = args.birthday_discount_pct;
                const total = this.get_total_with_tax();
                
                // Override discount calculation
                lineVals.price = -1 * (total * discountPct / 100);
                lineVals.reward_identifier_code = `birthday_${partner.id}_${discountPct}`;
            }
        }
        
        return lineVals;
    },

    _getRealCouponPoints(coupon_id) {
        let points = 0;
        const dbCoupon = this.models["loyalty.card"].get(coupon_id);
        if (dbCoupon) {
            points += dbCoupon.points;
        }
        Object.values(this.uiState.couponPointChanges).some((pe) => {
            if (pe.coupon_id === coupon_id) {
                if (this.models["loyalty.program"].get(pe.program_id).applies_on !== "future") {
                    points += pe.points;
                }
                return true;
            }
            return false;
        });
        for (const line of this.get_orderlines()) {
            if (line.is_reward_line && line.coupon_id?.id === coupon_id) {
                points -= line.points_cost;
            }
        }
        return points;
    },

    _getDiscountableOnCheapest(reward) {
        const applicableProductIds = new Set(
            (reward.all_discount_product_ids || []).map((p) => p.id)
        );

        let orderLines = this.get_orderlines();

        if (applicableProductIds.size > 0) {
            orderLines = orderLines.filter((line) =>
                applicableProductIds.has(line.product_id.id)
            );
        }

        if (!orderLines.length) {
            return { discountable: 0, discountablePerTax: {} };
        }

        const cheapestLine = orderLines.reduce((minLine, line) => {
            return line.getComboTotalPriceWithoutTax() <
                minLine.getComboTotalPriceWithoutTax()
                ? line
                : minLine;
        });

        const taxKey = cheapestLine.tax_ids.map((t) => t.id);
        const amount = cheapestLine.getComboTotalPriceWithoutTax();

        return {
            discountable: amount,
            discountablePerTax: { [taxKey]: amount },
        };
    }
});
