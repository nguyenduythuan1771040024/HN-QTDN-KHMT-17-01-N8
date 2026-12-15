/** @odoo-module **/

import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { formatDate, formatDateTime } from "@web/views/fields/formatters";
import { DateTimeField } from "@web/views/fields/datetime/datetime_field";

/**
 * Force numeric Vietnamese date formatting (dd/MM/yyyy from res.lang.date_format)
 * across ALL Odoo 20 list, form, and kanban views instead of abbreviated US dates
 * such as "Apr 12, 1986".
 */
function formatNumericDate(value, options = {}) {
    return formatDate(value, { ...options, numeric: true });
}
formatNumericDate.extractOptions = (fieldInfo) => ({
    ...(formatDate.extractOptions ? formatDate.extractOptions(fieldInfo) : {}),
    numeric: true,
});

function formatNumericDateTime(value, options = {}) {
    return formatDateTime(value, { ...options, numeric: true });
}
formatNumericDateTime.extractOptions = (fieldInfo) => ({
    ...(formatDateTime.extractOptions ? formatDateTime.extractOptions(fieldInfo) : {}),
    numeric: true,
});

registry.category("formatters").add("date", formatNumericDate, { force: true });
registry.category("formatters").add("datetime", formatNumericDateTime, { force: true });

patch(DateTimeField.prototype, {
    getFormattedValue(valueIndex, _numeric = true) {
        return super.getFormattedValue(valueIndex, true);
    },
});
