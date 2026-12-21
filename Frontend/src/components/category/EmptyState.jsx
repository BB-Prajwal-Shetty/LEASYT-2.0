import { SearchX } from 'lucide-react';
import './EmptyState.css';

function EmptyState({ title, description, actionLabel, onAction }) {
  return (
    <div className="leasyt-empty" role="status" aria-live="polite">
      <div className="leasyt-empty__icon">
        <SearchX size={28} strokeWidth={1.6} aria-hidden="true" />
      </div>
      <h3 className="leasyt-empty__title">{title}</h3>
      <p className="leasyt-empty__description">{description}</p>
      {actionLabel && onAction && (
        <button
          type="button"
          className="leasyt-empty__button"
          onClick={onAction}
        >
          {actionLabel}
        </button>
      )}
    </div>
  );
}

export default EmptyState;