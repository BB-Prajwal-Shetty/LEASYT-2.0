import { Link } from 'react-router-dom';
import './CategoryGrid.css';

const categories = [
  {
    name: 'Books',
    path: '/categories/books',
    image: 'https://images.unsplash.com/photo-1495446815901-a7297e633e8d?w=400&q=80',
    count: '1,200+',
  },
  {
    name: 'Costumes',
    path: '/categories/costumes',
    image: 'https://images.unsplash.com/photo-1509631179647-0177331693ae?w=400&q=80',
    count: '450+',
  },
  {
    name: 'Jewellery',
    path: '/categories/jewellery',
    image: 'https://images.unsplash.com/photo-1515562141207-7a88fb7ce338?w=400&q=80',
    count: '380+',
  },
  {
    name: 'Gadgets',
    path: '/categories/gadgets',
    image: 'https://images.unsplash.com/photo-1468495244123-6c6c332eeece?w=400&q=80',
    count: '620+',
  },
  {
    name: 'Accessories',
    path: '/categories/accessories',
    image: 'https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=400&q=80',
    count: '510+',
  },
];

function CategoryGrid() {
  return (
    <section className="section categories">
      <div className="container">
        <h2 className="section-title">Browse by Category</h2>
        <p className="section-subtitle">
          Find the perfect item for your occasion from our curated collection
        </p>

        <div className="category-grid">
          {categories.map((cat) => (
            <Link key={cat.name} to={cat.path} className="category-card">
              <div className="category-image">
                <img src={cat.image} alt={cat.name} loading="lazy" />
              </div>
              <div className="category-info">
                <h3>{cat.name}</h3>
                <span>{cat.count} items</span>
              </div>
            </Link>
          ))}
        </div>
      </div>
    </section>
  );
}

export default CategoryGrid;
