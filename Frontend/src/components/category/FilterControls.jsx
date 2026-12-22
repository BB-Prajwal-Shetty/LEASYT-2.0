import { RotateCcw, SlidersHorizontal, Star, X } from 'lucide-react';
import './FilterControls.css';

const RATING_OPTIONS = [
  { label: 'All ratings', value: 0 },
  { label: '4.5 & up', value: 4.5 },
  { label: '4.0 & up', value: 4.0 },
  { label: '3.5 & up', value: 3.5 },
];

function FilterControls({
  priceBounds,
  minPrice,
  maxPrice,
  onMinPriceChange,
  onMaxPriceChange,
  minRating,
  onMinRatingChange,
  onClearFilters,
  activeFilterCount,
  isOpenOnMobile,
  onCloseMobile,
}) {
  const sliderValue =
    maxPrice === ''
      ? priceBounds.max
      : Math.min(Math.max(Number(maxPrice) || 0, 0), priceBounds.max);

  return (
    <aside
      id="leasyt-filter-panel"
      className={`leasyt-filters ${isOpenOnMobile ? 'is-open' : ''}`}
      aria-label="Product filters"
    >
      <div className="leasyt-filters__header">
        <div className="leasyt-filters__heading">
          <SlidersHorizontal size={16} aria-hidden="true" />
          <h2>Filters</h2>
          {activeFilterCount > 0 && (
            <span className="leasyt-filters__count">{activeFilterCount}</span>
          )}
        </div>

        <button
          type="button"
          className="leasyt-filters__close"
          onClick={onCloseMobile}
          aria-label="Close filters"
        >
          <X size={18} aria-hidden="true" />
        </button>
      </div>

      {/* Price Filter */}
      <div className="leasyt-filters__section">
        <div className="leasyt-filters__label-row">
          <span className="leasyt-filters__label">Price per day (₹)</span>
          <span className="leasyt-filters__hint">
            Up to ₹{sliderValue.toLocaleString('en-IN')}
          </span>
        </div>

        <input
          type="range"
          min={0}
          max={priceBounds.max}
          step={priceBounds.step}
          value={sliderValue}
          onChange={(event) => onMaxPriceChange(event.target.value)}
          className="leasyt-filters__slider"
          aria-label="Maximum daily rental price"
        />

        <div className="leasyt-filters__range-scale">
          <span>₹0</span>
          <span>₹{priceBounds.max.toLocaleString('en-IN')}</span>
        </div>

        <div className="leasyt-filters__inputs">
          <div className="leasyt-filters__field">
            <label htmlFor="leasyt-min-price">Min (₹)</label>
            <input
              id="leasyt-min-price"
              type="number"
              min="0"
              placeholder="0"
              value={minPrice}
              onChange={(event) => onMinPriceChange(event.target.value)}
            />
          </div>

          <span className="leasyt-filters__dash" aria-hidden="true">
            –
          </span>

          <div className="leasyt-filters__field">
            <label htmlFor="leasyt-max-price">Max (₹)</label>
            <input
              id="leasyt-max-price"
              type="number"
              min="0"
              placeholder={String(priceBounds.max)}
              value={maxPrice}
              onChange={(event) => onMaxPriceChange(event.target.value)}
            />
          </div>
        </div>
      </div>

      {/* Minimum Rating Filter */}
      <div className="leasyt-filters__section">
        <span className="leasyt-filters__label">Minimum sample rating</span>
        <div className="leasyt-filters__rating-list" role="radiogroup" aria-label="Minimum sample rating">
          {RATING_OPTIONS.map((option) => {
            const isSelected = minRating === option.value;
            return (
              <button
                key={option.value}
                type="button"
                role="radio"
                aria-checked={isSelected}
                className={`leasyt-filters__rating-btn ${
                  isSelected ? 'is-active' : ''
                }`}
                onClick={() => onMinRatingChange(option.value)}
              >
                {option.value > 0 && (
                  <Star
                    size={13}
                    fill="currentColor"
                    className="leasyt-filters__rating-star"
                    aria-hidden="true"
                  />
                )}
                <span>{option.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Clear All Action */}
      <div className="leasyt-filters__footer">
        <button
          type="button"
          className="leasyt-filters__clear"
          onClick={onClearFilters}
          disabled={activeFilterCount === 0}
        >
          <RotateCcw size={15} aria-hidden="true" />
          Clear all filters
        </button>
      </div>
    </aside>
  );
}

export default FilterControls;