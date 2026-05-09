/** @odoo-module */

import { _t } from "@web/core/l10n/translation";
import { PosStore } from "@point_of_sale/app/store/pos_store";
import { patch } from "@web/core/utils/patch";
import { makeActionAwaitable } from "@point_of_sale/app/store/make_awaitable_dialog";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";

const pointsForProgramsCountedRules = {};
function inverted(fn) {
    return (arg) => !fn(arg);
}

let nextId = -1;
export function loyaltyIdsGenerator() {
    return nextId--;
}

patch(PosStore.prototype, {

    setup() {
        super.setup(...arguments);
        this.promotions = [];
        this.bus.trigger('DISPLAY-PROMOTIONS');
    },

    async doPrintInvoice(orderId) {
        // force invoice biar lgsg tampil di tab baru tanpa download
        let order = orderId.id;
        let companyId = orderId.company_id.id;

        const url = `/report/pdf/thinq_pos.report_pos_invoice/${order}?download=false&cid=${companyId}`;
        window.open(url, "_blank");
    },


    async editPartner(partner) {
        const record = await makeActionAwaitable(
            this.action,
            "thinq_pos.thinq_res_partner_action_edit_pos",
            {
                props: { resId: partner?.id },
                additionalContext: this.editPartnerContext(),
            }
        );
        const newPartner = await this.data.read("res.partner", record.config.resIds);
        return newPartner[0];
    },

    async pay() {
        let currentOrder = this.get_order();
        if (!currentOrder.get_partner()) {
            await this.selectPartner();
        } else if (await this.hasLens()) {
            await this.createRefractions();
            await super.pay();
        } else {
            await super.pay();
        }
    },

    editPartnerContext(partner) {
        let context = super.editPartnerContext(partner);
        context.default_is_customer_store = true;
        return context;
    },

    async selectPartner() {
        let currentPartner = await super.selectPartner();
        this.displayPromotions();
        this.bus.trigger('DISPLAY-PROMOTIONS');
        return currentPartner;
    },

    add_new_order() {
        const order = super.add_new_order(...arguments);
        this.bus.trigger('DISPLAY-PROMOTIONS');
        return order;
    },

    displayPromotions() {
        const currentPartner = this.get_order()?.get_partner();
        if (currentPartner) {
            this.promotions = this.getPotentialRewards();
        } else {
            this.promotions = [];
        }
        return this.promotions;
    },

    /**
     * Helper function untuk cek birthday dalam range dinamis berdasarkan program
     * @param {string} birthdayStr - Format 'YYYY-MM-DD'
     * @param {number} minThreshold - Days before (H-X)
     * @param {number} maxThreshold - Days after (H+X)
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

        // Calculate difference in days (bisa negatif atau positif)
        const diffDays = Math.floor((today - birthday) / (1000 * 60 * 60 * 24));

        // diffDays negatif = belum ulang tahun (sebelum H)
        // diffDays 0 = hari H
        // diffDays positif = sudah ulang tahun (setelah H)
        
        // Validasi: -minThreshold <= diffDays <= maxThreshold
        return diffDays >= -minThreshold && diffDays <= maxThreshold;
    },

    /**
     * Override: Format birthday reward description dengan threshold dinamis
     */
    getPotentialRewards() {
        const order = this.get_order();
        const partner = order ? order.get_partner() : null;

        let rewards = [];
        if (order) {
            const claimableRewards = order.getClaimableRewards();
            rewards = claimableRewards.filter(
                ({ reward }) => reward.program_id.program_type !== "ewallet"
            );
        }

        const result = {};
        const discountRewards = rewards.filter(({ reward }) => reward.reward_type == "discount");
        const freeProductRewards = rewards.filter(({ reward }) => reward.reward_type == "product");
        const potentialFreeProductRewards = this.getPotentialFreeProductRewards();
        const avaiRewards = [
            ...potentialFreeProductRewards,
            ...discountRewards,
            ...freeProductRewards,
        ];

        // Step 1: kalau tidak ada partner, langsung kosongkan birthday rewards
        if (!partner) {
            const nonBirthdayRewards = avaiRewards.filter(
                (r) => !r.reward.has_birthday_reward
            );
            return nonBirthdayRewards;
        }

        // Step 2: kalau ada partner, lakukan validasi birthday dengan threshold dinamis
        for (const reward of avaiRewards) {
            if (reward.reward.has_birthday_reward) {
                const program = reward.reward.program_id;
                const minThreshold = program.min_threshold_birthday ?? 2;
                const maxThreshold = program.max_threshold_birthday ?? 2;

                // Validasi dengan threshold dari program
                if (this.isBirthdayWithinRange(partner.birthday, minThreshold, maxThreshold)) {
                    result[reward.reward.id] = reward;
                }
            } else {
                result[reward.reward.id] = reward;
            }
        }

        // --- NEW: filter out per-unit rewards that currently have no eligible order line ---
        const filteredResult = {};
        for (const [rid, rewardInfo] of Object.entries(result)) {
            try {
                const rewardObj = rewardInfo.reward || {};
                // detect per unit
                const isPerUnit = rewardObj.grant_type === "per_unit_paid"
                    || rewardObj.grant_type === "per_unit"
                    || rewardObj.per_unit === true
                    || rewardObj.per_unit_paid === true
                    || rewardObj.grant_per_unit === true
                    || rewardObj.grant === "per_unit_paid";
                const minPurchase = rewardObj.minimum_purchase
                    || rewardObj.min_purchase
                    || rewardObj.minimum_purchase_amount
                    || rewardObj.minimum_purchase_value
                    || 0;
                if (isPerUnit && minPurchase > 0) {
                    // check lines on current order for eligibility
                    const hasEligible = this.get_order().lines.some(line => {
                        const comboPrice = typeof line.getComboTotalPriceWithoutTax === "function"
                            ? line.getComboTotalPriceWithoutTax()
                            : (line.price_unit || 0) * (line.qty || 1);
                        const unitPrice = line.price_unit || (comboPrice / (line.qty || 1));
                        return unitPrice >= minPurchase || comboPrice >= minPurchase;
                    });
                    if (!hasEligible) {
                        // skip adding this reward to available list
                        continue;
                    }
                }
                filteredResult[rid] = rewardInfo;
            } catch (e) {
                // if any error, fallback to include the reward
                filteredResult[rid] = rewardInfo;
            }
        }

        // Override birthday reward description
        const enhancedRewards = Object.values(result).map(rewardInfo => {
            if (rewardInfo.reward.has_birthday_reward && partner && partner.birthday) {
                const age = order.getCustomerAge();
                
                rewardInfo.reward.description = `${age}% on your order cause it's your birthday gift`;
                
                if (rewardInfo.reward.reward_product_id) {
                    rewardInfo.reward.reward_product_id.display_name = `${age}% on your order cause it's your birthday gift`;
                }
                
                rewardInfo.birthday_discount_pct = age;
            }
            return rewardInfo;
        });

        return enhancedRewards;
    },

    /**
     * Validasi birthday dengan threshold dari program yang spesifik
     */
    partnerBirthdayValid(program = null) {
        const partner = this.get_order().get_partner();
        if (!partner || !partner.birthday) {
            return false;
        }

        // Jika ada program, gunakan threshold dari program tersebut
        if (program) {
            const minThreshold = program.min_threshold_birthday || 2;
            const maxThreshold = program.max_threshold_birthday || 2;
            return this.isBirthdayWithinRange(partner.birthday, minThreshold, maxThreshold);
        }

        // Default: gunakan threshold 7 hari (backward compatible)
        return this.isBirthdayWithinRange(partner.birthday, 0, 7);
    },

    // DEPRECATED - kept for backward compatibility
    isBirthdayWithin7Days(birthdayStr) {
        return this.isBirthdayWithinRange(birthdayStr, 0, 7);
    },

    async addLineToCurrentOrder(vals, opts = {}, configure = true) {
        await super.addLineToCurrentOrder(vals, opts, configure);
        this.bus.trigger('DISPLAY-PROMOTIONS');
    },

    async hasLens() {
        await this.syncAllOrders({ orders: [this.get_order()] });
        let lines = this.get_order().lines;
        const hasLens = lines.some((line) => line.product_id.is_lens === true);
        return hasLens;
    },

    isAllRefractionCreated() {
        for (const _k in this.get_order().lines) {
            var line = this.get_order().lines[_k];
            if (line.product_id.is_lens) {
                if (!line.refraction_created) {
                    return false;
                }
            }
        }
        return true;
    },

    async editRefractions() {
        let ids = await this.availableRefractions();
        if (!ids || ids.length == 0) {
            await this.createRefractions();
        } else {
            await this._editRefractions(ids);
        }
    },

    async availableRefractions() {
        return await this.data.call(
            'pos.order.refraction',
            "available_refractions",
            [this.get_order().pos_reference]);
    },

    async createRefractions() {
        let products = this.getLensProducts();
        let resp = await this.data.call(
            'pos.order.refraction',
            "create_refractions",
            [this.get_order().pos_reference, products]);

        if (resp) {
            let ids = [];
            for (const k in resp) {
                ids.push(resp[k].id);
            }
            if (ids.length > 0) {
                await this._editRefractions(ids);
            }
        }
    },

    async _editRefractions(ids) {
        const frame_ids = [];
        const lines = this.get_order().lines;

        for (const line of lines) {
            if (line.product_id.is_frame) {
                frame_ids.push(line.product_id.id);
            }
            if (line.product_id.is_lens) {
                line.set_refraction_created(true);
            }
        }

        return new Promise(async (resolve) => {
            await this.action.doAction("thinq_pos.pos_order_refraction_action", {
                props: {
                    resId: this.get_order().id,
                    onSave: async (record) => {
                        const refraction_lines = await this.data.read(
                            "pos.order.refraction",
                            record.evalContext.refraction_line_ids
                        );

                        // Updated validation: Only check mandatory fields
                        const missing_mandatory_fields = refraction_lines.some((line) => {
                            return (
                                !line.side ||           // Side: Mandatory (Selection)
                                line.axis === null ||   // Axis: Mandatory (Integer) 
                                line.axis === undefined ||
                                // line.axis === 0 ||
                                line.pd === null ||     // MPD: Mandatory (Integer)
                                line.pd === undefined 
                                // line.pd === 0           // MPD should not be 0
                            );
                        });

                        if (missing_mandatory_fields) {
                            this.dialog.add(AlertDialog, {
                                title: _t("Data Wajib Tidak Lengkap"),
                                body: _t("Pastikan field wajib terisi di setiap baris Refraction:\n• Side (Left/Right)"),
                            });
                            return;
                        }

                        // ini dinonaktifkan dulu sesuai request bisnis -> terkait Validasi frame yang belum dialokasikan ke lensa
                        
                        // const used_frame_ids = [
                        //     ...new Set(
                        //         refraction_lines
                        //             .map((line) => line.frame_id)
                        //             .filter((id) => !!id)
                        //     ),
                        // ];

                        // const unused_frames = frame_ids.filter(
                        //     (fid) => !used_frame_ids.includes(fid)
                        // );

                        // if (unused_frames.length > 0) {
                        //     this.dialog.add(AlertDialog, {
                        //         title: _t("Frame Belum Dialokasikan"),
                        //         body: _t(
                        //             "Ada frame yang dibeli tetapi belum di-assign ke lensa mana pun. Mohon cek kembali."
                        //         ),
                        //     });
                        //     return;
                        // }

                        this.action.doAction({ type: "ir.actions.act_window_close" });
                        resolve(true);
                    },
                },
                additionalContext: {
                    frame_ids: frame_ids,
                },
            });
        });
    },

    getLensProducts() {
        let orderlines = this.get_order().lines;
        let products = [];
        for (const key in orderlines) {
            var line = orderlines[key];
            if (line.product_id.is_lens) {
                for (var i = 0; i < line.qty; i++) {
                    products.push({
                        line_index: parseInt(key) + i,
                        product_id: line.product_id.id
                    });
                }
            }
        }
        return products;
    },

    async cleanRefractionsData() {
        await this.data.call(
            'pos.order.refraction',
            "clean_refractions_data",
            [this.get_order().pos_reference]);
    },

    async updatePrograms() {
        const order = this.get_order();
        // 'order.delivery_provider_id' check is used for UrbanPiper orders (as loyalty points and rewards are not allowed for UrbanPiper orders)
        if (!order || order.delivery_provider_id) {
            return;
        }
        const changesPerProgram = {};
        const programsToCheck = new Set();
        // By default include all programs that are considered 'applicable'
        for (const program of this.models["loyalty.program"].getAll()) {
            if (order._programIsApplicable(program)) {
                programsToCheck.add(program.id);
            }
        }
        for (const pe of Object.values(order.uiState.couponPointChanges)) {
            if (!changesPerProgram[pe.program_id]) {
                changesPerProgram[pe.program_id] = [];
                programsToCheck.add(pe.program_id);
            }
            changesPerProgram[pe.program_id].push(pe);
        }
        for (const coupon of order._code_activated_coupon_ids) {
            programsToCheck.add(coupon.program_id.id);
        }
        const programs = [...programsToCheck].map((programId) =>
            this.models["loyalty.program"].get(programId)
        );
        const pointsAddedPerProgram = order.pointsForPrograms(programs);
        for (const program of this.models["loyalty.program"].getAll()) {
            // Future programs may split their points per unit paid (gift cards for example), consider a non applicable program to give no points
            const pointsAdded = order._programIsApplicable(program)
                ? pointsAddedPerProgram[program.id]
                : [];
            // For programs that apply to both (loyalty) we always add a change of 0 points, if there is none, since it makes it easier to
            //  track for claimable rewards, and makes sure to load the partner's loyalty card.
            if (program.is_nominative && !pointsAdded.length && order.get_partner()) {
                pointsAdded.push({ points: 0 });
            }
            const oldChanges = changesPerProgram[program.id] || [];
            // Update point changes for those that exist
            for (
                let idx = 0;
                idx < Math.min(pointsAdded.length, oldChanges.length) && !oldChanges[idx].manual;
                idx++
            ) {
                Object.assign(oldChanges[idx], pointsAdded[idx]);
            }
            if (pointsAdded.length < oldChanges.length || !order._programIsApplicable(program)) {
                const removedIds = oldChanges.map((pe) => pe.coupon_id);
                order.uiState.couponPointChanges = Object.fromEntries(
                    Object.entries(order.uiState.couponPointChanges).filter(([k, pe]) => {
                        return !removedIds.includes(pe.coupon_id);
                    })
                );
            } else if (pointsAdded.length > oldChanges.length) {
                const pointsCount = pointsAdded.reduce((acc, pointObj) => {
                    const { points, barcode = "", gift_code = "" } = pointObj;
                    const key =
                        barcode && gift_code
                            ? `${points}-${barcode}-${gift_code}`
                            : barcode
                            ? `${points}-${barcode}`
                            : gift_code
                            ? `${points}--${gift_code}`
                            : `${points}`;

                    acc[key] = (acc[key] || 0) + 1;
                    return acc;
                }, {});

                oldChanges.forEach((pointObj) => {
                    const { points, barcode = "", gift_code = "" } = pointObj;
                    const key =
                        barcode && gift_code
                            ? `${points}-${barcode}-${gift_code}`
                            : barcode
                            ? `${points}-${barcode}`
                            : gift_code
                            ? `${points}--${gift_code}`
                            : `${points}`;

                    if (pointsCount[key] && pointsCount[key] > 0) {
                        pointsCount[key]--;
                    }
                });

                // Get new points added which are not in oldChanges
                const newPointsAdded = [];
                Object.keys(pointsCount).forEach((key) => {
                    const [points, barcode = "", gift_code = ""] = key.split("-");
                    while (pointsCount[key] > 0) {
                        newPointsAdded.push({ points: Number(points), barcode, gift_code });
                        pointsCount[key]--;
                    }
                });
                for (const pa of newPointsAdded) {
                    const coupon = await this.couponForProgram(program);
                    if (coupon.automate_loyalty_card_creation && coupon.program_id.program_type == 'loyalty') { // This can happen if the program is not nominative for example, in that case we don't want to add a change for it
                        continue;
                    }
                    const couponPointChange = {
                        points: pa.points,
                        program_id: program.id,
                        coupon_id: coupon.id,
                        barcode: pa.barcode,
                        appliedRules: pointsForProgramsCountedRules[program.id],
                    };
                    if (program && program.program_type === "gift_card") {
                        couponPointChange.product_id =
                            order.get_selected_orderline()?.product_id.id;
                        couponPointChange.expiration_date = serializeDate(
                            luxon.DateTime.now().plus({ year: 1 })
                        );
                        couponPointChange.code =
                            order.get_selected_orderline()?.gift_code || pa.gift_code;
                        couponPointChange.partner_id = order.get_partner()?.id;
                    }

                    order.uiState.couponPointChanges[coupon.id] = couponPointChange;
                }
            }
        }

        // Also remove coupons from _code_activated_coupon_ids if their program applies_on current orders and the program does not give any points
        const toUnlink = order._code_activated_coupon_ids.filter(
            inverted((coupon) => {
                const program = coupon.program_id;
                if (
                    program.applies_on === "current" &&
                    pointsAddedPerProgram[program.id].length === 0
                ) {
                    return false;
                }
                return true;
            })
        );
        order.update({ _code_activated_coupon_ids: [["unlink", ...toUnlink]] });
    },

    async fetchLoyaltyCard(programId, partnerId) {
        const coupon = this.models["loyalty.card"].find(
            (c) => c.partner_id?.id === partnerId && c.program_id?.id === programId
        );
        if (coupon) {
            return coupon;
        }
        const fetchedCoupons = await this.fetchCoupons([
            ["partner_id", "=", partnerId],
            ["program_id", "=", programId],
        ]);
        let dbCoupon = fetchedCoupons.length > 0 ? fetchedCoupons[0] : null;
        if (!dbCoupon) {
            dbCoupon = await this.models["loyalty.card"].create({
                id: loyaltyIdsGenerator(),
                code: null,
                program_id: this.models["loyalty.program"].get(programId),
                partner_id: this.models["res.partner"].get(partnerId),
                points: 0,
                expiration_date: null,
                automate_loyalty_card_creation: true,
            });
        }
        return dbCoupon;
    },
});