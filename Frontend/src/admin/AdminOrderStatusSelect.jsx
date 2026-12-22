import { STATUS_LABELS } from '../utils/orderLabels';

function AdminOrderStatusSelect({ orderId, status, onChange, disabled = false }) {
  const selectedStatus = Object.hasOwn(STATUS_LABELS, status)
    ? status
    : 'demo-confirmed';

  return (
    <label className="admin-status-select">
      <span className="admin-sr-only">Update status for order {orderId}</span>
      <select
        value={selectedStatus}
        onChange={(event) => onChange(event.target.value)}
        disabled={disabled}
      >
        {Object.entries(STATUS_LABELS).map(([value, label]) => (
          <option value={value} key={value}>
            {label}
          </option>
        ))}
      </select>
    </label>
  );
}

export default AdminOrderStatusSelect;
