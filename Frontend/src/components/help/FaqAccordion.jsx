import { ChevronDown } from 'lucide-react';

function FaqAccordion({ faqs, openFaqId, onToggle }) {
  return (
    <div className="help-accordion">
      {faqs.map((faq) => {
        const isOpen = openFaqId === faq.id;
        const panelId = `${faq.id}-panel`;
        const buttonId = `${faq.id}-button`;

        return (
          <article
            key={faq.id}
            className={`help-accordion__item ${isOpen ? 'is-open' : ''}`}
          >
            <h3 className="help-accordion__heading">
              <button
                id={buttonId}
                type="button"
                className="help-accordion__trigger"
                aria-expanded={isOpen}
                aria-controls={panelId}
                onClick={() => onToggle(faq.id)}
              >
                <span className="help-accordion__question-wrap">
                  <span className="help-accordion__tag">
                    {faq.categoryLabel}
                  </span>
                  <span className="help-accordion__question">
                    {faq.question}
                  </span>
                </span>
                <ChevronDown
                  size={19}
                  className="help-accordion__chevron"
                  aria-hidden="true"
                />
              </button>
            </h3>
            <div
              id={panelId}
              role="region"
              aria-labelledby={buttonId}
              aria-hidden={!isOpen}
              className="help-accordion__panel"
            >
              <div className="help-accordion__panel-inner">
                <p className="help-accordion__answer">{faq.answer}</p>
              </div>
            </div>
          </article>
        );
      })}
    </div>
  );
}

export default FaqAccordion;
