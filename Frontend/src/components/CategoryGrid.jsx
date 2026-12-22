import { Link } from 'react-router-dom';
import { CATEGORY_LIST, PRODUCTS } from '../data/categoryData';
import './CategoryGrid.css';

const categoryImages = {
  books: 'https://images.unsplash.com/photo-1495446815901-a7297e633e8d?w=400&q=80',
  costumes: 'https://images.unsplash.com/photo-1509631179647-0177331693ae?w=400&q=80',
  jewellery: 'https://images.unsplash.com/photo-1515562141207-7a88fb7ce338?w=400&q=80',
  gadgets: 'https://images.unsplash.com/photo-1468495244123-6c6c332eeece?w=400&q=80',
  accessories: 'https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=400&q=80',
};

function CategoryGrid() {
  return (
    <section className="section categories">
      <div className="container">
        <h2 className="section-title">Browse by Category</h2>
        <p className="section-subtitle">
          Find the perfect item for your occasion from our curated collection
        </p>

        <div className="category-grid">
          {CATEGORY_LIST.map((category) => {
            const productCount = PRODUCTS.filter(
              (product) => product.category === category.slug
            ).length;

            return (
              <Link
                key={category.slug}
                to={`/categories/${category.slug}`}
                className="category-card"
              >
                <div className="category-image">
                  <img
                    src={categoryImages[category.slug]}
                    alt={category.name}
                    loading="lazy"
                  />
                </div>
                <div className="category-info">
                  <h3>{category.name}</h3>
                  <span>{productCount} demo products</span>
                </div>
              </Link>
            );
          })}
        </div>
      </div>
    </section>
  );
}

export default CategoryGrid;
