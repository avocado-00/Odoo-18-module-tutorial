import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { FormStatusIndicator } from "@web/views/form/form_status_indicator/form_status_indicator";
import { formView } from "@web/views/form/form_view";

class BookingFormStatus extends FormStatusIndicator {
    static template = "room_booking.FormStatus";
}

class BookingFormController extends FormController {
    static template = "room_booking.Form";
    static components = { ...FormController.components, FormStatusIndicator: BookingFormStatus };

    async goBack() {
        const record = this.model.root;
        if (await record.isDirty()) {
            this.dialogService.add(ConfirmationDialog, {
                body: _t("Leave this form and discard your unsaved changes?"),
                confirmLabel: _t("Discard and go back"),
                cancelLabel: _t("Keep editing"),
                cancel: () => {},
                confirm: async () => {
                    await record.discard();
                    this.env.config.historyBack();
                },
            });
        } else {
            this.env.config.historyBack();
        }
    }
}

registry.category("views").add("room_booking_form", {
    ...formView,
    Controller: BookingFormController,
});
