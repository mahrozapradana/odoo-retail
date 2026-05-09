/** @odoo-module **/

import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { patch } from "@web/core/utils/patch";

export class BarcodeScannerListController extends ListController {
    setup() {
        super.setup();
        this.action = useService("action");
        this.orm = useService("orm");
    }

    /**
     * Open barcode scanner wizard
     */
    async onClickBarcodeScanner() {
        const context = this.props.context || {};
        const adjustmentId = context.adjustment_id;
        
        if (!adjustmentId) {
            console.error("No adjustment_id found in context");
            return;
        }

        // Open wizard with adjustment_id
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Scan Barcode",
            res_model: "barcode.scanner.wizard",
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
            context: {
                default_adjustment_id: adjustmentId,
            },
        }, {
            onClose: () => {
                // Reload list after wizard closes
                this.model.root.load();
            }
        });
    }
}

export const barcodeScannerListView = {
    ...listView,
    Controller: BarcodeScannerListController,
    buttonTemplate: "thinq_inventory_adjustment.BarcodeScannerListView.Buttons",
};

registry.category("views").add("barcode_scanner_list", barcodeScannerListView);

// Patch FormController untuk barcode auto-enter di wizard
patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);

        // Check jika ini adalah barcode scanner wizard
        if (this.props.resModel === "barcode.scanner.wizard") {
            const observer = new MutationObserver(() => {
                // Cari field barcode di wizard
                const barcodeField = document.querySelector('div[name="barcode"] input.o_input');
                if (barcodeField) {
                    barcodeField.focus(); // Auto focus ke field barcode
                    
                    // Add event listener untuk auto-enter
                    barcodeField.addEventListener("input", (ev) => {
                        // Clear timer sebelumnya jika ada
                        clearTimeout(this.barcodeTimer);
                        
                        // Set timer baru untuk 0.8 detik (800ms)
                        this.barcodeTimer = setTimeout(() => {
                            // Trigger Enter event setelah 0.8 detik tidak ada input
                            const enterEvent = new KeyboardEvent("keydown", {
                                key: "Enter",
                                code: "Enter",
                                keyCode: 13,
                                which: 13,
                                bubbles: true,
                            });
                            ev.target.dispatchEvent(enterEvent);
                        }, 800); // 0.8 detik
                    });
                    
                    // Disconnect observer setelah menemukan field
                    observer.disconnect();
                }
            });

            // Observe DOM changes untuk menunggu field barcode muncul
            observer.observe(document.body, {
                childList: true,
                subtree: true,
            });
        }
    },
});