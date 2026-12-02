import { Component, useState, xml } from "@odoo/owl";
import { deserializeDateTime, serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

class SlotFinder extends Component {
    static props = standardWidgetProps;
    static template = xml`
        <button type="button" class="btn btn-secondary" t-on-click="find"
                t-att-disabled="state.busy || !props.record.data.resource_id || !props.record.data.start_datetime || !props.record.data.end_datetime">
            Find Next Slot
        </button>`;

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({ busy: false });
    }

    async find() {
        const record = this.props.record;
        const { resource_id, start_datetime, end_datetime } = record.data;
        this.state.busy = true;
        try {
            const [start, end] = await this.orm.call("room.booking", "suggest_next_slot", [
                record.resId ? [record.resId] : [], resource_id[0],
                serializeDateTime(start_datetime), serializeDateTime(end_datetime),
            ]);
            if (record === this.props.record && record.data.resource_id?.[0] === resource_id[0]
                && record.data.start_datetime === start_datetime && record.data.end_datetime === end_datetime) {
                if (start === serializeDateTime(start_datetime)) {
                    this.notification.add(_t("Your selected time is available."), { type: "success" });
                    return;
                }
                await record.update({ start_datetime: deserializeDateTime(start), end_datetime: deserializeDateTime(end) });
            }
        } finally {
            this.state.busy = false;
        }
    }
}

registry.category("view_widgets").add("room_booking_slot_finder", { component: SlotFinder });
