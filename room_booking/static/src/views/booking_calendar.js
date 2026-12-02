import { registry } from "@web/core/registry";
import { CalendarModel } from "@web/views/calendar/calendar_model";
import { calendarView } from "@web/views/calendar/calendar_view";

class BookingCalendarModel extends CalendarModel {
    computeDomain(data) {
        return [...super.computeDomain(data), ["state", "in", ["requested", "confirmed"]]];
    }
}

registry.category("views").add("room_booking_calendar", {
    ...calendarView,
    Model: BookingCalendarModel,
});
