import ProductCard from './ProductCard';
import './ProductSection.css';

function ProductSection({ title, subtitle, products, muted = false }) {
  return (
    <section className={`section product-section${muted ? ' product-section--muted' : ''}`}>
      <div className="container">
        <h2 className="section-title">{title}</h2>
        {subtitle && <p className="section-subtitle">{subtitle}</p>}

        <div className="product-grid">
          {products.map((product) => (
            <ProductCard key={product.id} product={product} />
          ))}
        </div>
      </div>
    </section>
  );
}

export default ProductSection;
