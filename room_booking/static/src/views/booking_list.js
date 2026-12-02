import { registry } from "@web/core/registry";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

class BookingListController extends ListController {
    static template = "room_booking.BookingList";
}

registry.category("views").add("room_booking_list", {
    ...listView,
    Controller: BookingListController,
});
