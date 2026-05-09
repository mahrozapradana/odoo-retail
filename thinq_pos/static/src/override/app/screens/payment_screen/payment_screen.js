import { _t } from "@web/core/l10n/translation";
import { PaymentScreen } from '@point_of_sale/app/screens/payment_screen/payment_screen';
import { patch } from "@web/core/utils/patch";
import { useState } from "@odoo/owl";

patch(PaymentScreen.prototype, {
    setup() {
        super.setup();
        this.state = useState({
            pdfSrc: null,
        });
    },

    async loadPdfPreview() {
        try {
        const order = this.pos.get_order();
        if (!order || !order.id) {
            return;
        }

        const result = await this.pos.data.call(
            "pos.order",
            "action_get_invoice_pdf_base64",
            [order.id],
        );

        const pdfBase64 = result.pdf_base64;
        this.state.pdfSrc = `data:application/pdf;base64,${pdfBase64}`;

        } catch (e) {
            console.error("PDF preview error:", e);
        }
    },

    shouldDownloadInvoice() {
        return false;
    },

    onMounted() {
        super.onMounted();
        if (!this.currentOrder.is_to_invoice()) {
            this.toggleIsToInvoice();
        }
        this.loadPdfPreview();
    }

})