export const ORDER_STATUS_LABELS = {
  pending: 'Pending',
  confirmed: 'Confirmed',
  processing: 'Processing',
  ready_for_delivery: 'Ready for delivery',
  out_for_delivery: 'Out for delivery',
  delivered: 'Delivered',
  return_requested: 'Return requested',
  returned: 'Returned',
  cancellation_requested: 'Cancellation requested',
  cancelled: 'Cancelled',
  completed: 'Completed',
};

export const ALLOWED_STATUS_TRANSITIONS = {
  pending: ['confirmed'],
  confirmed: ['processing'],
  processing: ['ready_for_delivery'],
  ready_for_delivery: ['out_for_delivery'],
  out_for_delivery: ['delivered'],
  delivered: ['completed'],
  returned: ['completed'],
  cancellation_requested: [],
  return_requested: [],
  cancelled: [],
  completed: [],
};

export function formatOrderStatusLabel(status) {
  if (!status) return 'Pending';
  if (Object.hasOwn(ORDER_STATUS_LABELS, status)) {
    return ORDER_STATUS_LABELS[status];
  }
  return String(status)
    .replace(/[_-]+/g, ' ')
    .replace(/^\w/, (char) => char.toUpperCase());
}

export function getAllowedNextStatuses(status) {
  return ALLOWED_STATUS_TRANSITIONS[status] || [];
}

function AdminOrderStatusSelect({
  orderId,
  status,
  onChange,
  disabled = false,
}) {
  const currentStatus = Object.hasOwn(ORDER_STATUS_LABELS, status)
    ? status
    : 'pending';
  const nextStatuses = getAllowedNextStatuses(currentStatus);
  const selectableStatuses = [currentStatus, ...nextStatuses];
  const hasTransitions = nextStatuses.length > 0;

  let disabledHint;
  if (
    currentStatus === 'cancellation_requested' ||
    currentStatus === 'return_requested'
  ) {
    disabledHint =
      'Pending customer requests must be resolved through the customer request review workflow.';
  } else if (!hasTransitions) {
    disabledHint = 'No further status transitions are available for this order.';
  }

  return (
    <label className="admin-status-select" title={disabledHint}>
      <span className="admin-sr-only">Update status for order {orderId}</span>
      <select
        value={currentStatus}
        onChange={(event) => {
          const nextValue = event.target.value;
          if (nextValue && nextValue !== currentStatus) {
            onChange(nextValue);
          }
        }}
        disabled={disabled || !hasTransitions}
      >
        {selectableStatuses.map((value) => (
          <option value={value} key={value}>
            {formatOrderStatusLabel(value)}
          </option>
        ))}
      </select>
    </label>
  );
}

export default AdminOrderStatusSelect;