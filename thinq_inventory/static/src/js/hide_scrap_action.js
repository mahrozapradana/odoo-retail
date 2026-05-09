/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ActionMenus } from "@web/search/action_menus/action_menus";
import { FormController } from "@web/views/form/form_controller";

patch(ActionMenus.prototype, {
    async getActionItems(props) {
        let result = await super.getActionItems(props);

        if (this.props.resModel !== "stock.picking") {
            return result;
        }

        return result.filter((item) => {
            const actionName = item.action?.name || item.description;
            return actionName !== "Scrap";
        });
    },
});

patch(FormController.prototype, {
    setup() {
        super.setup(...arguments);

        if (this.props.resModel !== "stock.picking") {
            return;
        }

        const hideScrapDropdownItem = () => {
            const actionMenuItems = document.querySelectorAll(
                ".o-dropdown--menu .dropdown-item, .o-dropdown--menu span.dropdown-item"
            );
            for (const item of actionMenuItems) {
                if (item.textContent?.trim() === "Scrap") {
                    item.remove();
                }
            }
        };

        const observer = new MutationObserver(() => {
            hideScrapDropdownItem();
        });

        observer.observe(document.body, {
            childList: true,
            subtree: true,
        });

        hideScrapDropdownItem();
    },
});
