import Header from '../components/Header';
import Hero from '../components/Hero';
import CategoryGrid from '../components/CategoryGrid';
import ProductSection from '../components/ProductSection';
import DeliveryBanner from '../components/DeliveryBanner';
import WhyChoose from '../components/WhyChoose';
import Testimonials from '../components/Testimonials';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';
import { PRODUCTS } from '../data/categoryData';

const productSections = [
  {
    title: 'Rental Picks',
    subtitle: 'A selection from the LEASYT demo catalogue',
    productIds: ['gadget-2', 'costume-9', 'book-1', 'jewellery-4'],
  },
  {
    title: 'Explore More',
    subtitle: 'More products from the demo catalogue',
    productIds: ['gadget-9', 'accessory-3', 'accessory-15', 'costume-18'],
    muted: true,
  },
  {
    title: 'More Rentals',
    subtitle: 'Browse additional demo catalogue products',
    productIds: ['gadget-5', 'jewellery-14', 'book-2', 'accessory-13'],
  },
];

const productsById = new Map(PRODUCTS.map((product) => [product.id, product]));

function Home() {
  return (
    <>
      <Header />
      <main className="main-content">
        <Hero />
        <CategoryGrid />
        {productSections.map((section) => (
          <ProductSection
            key={section.title}
            title={section.title}
            subtitle={section.subtitle}
            products={section.productIds
              .map((id) => productsById.get(id))
              .filter(Boolean)}
            muted={section.muted}
          />
        ))}
        <DeliveryBanner />
        <WhyChoose />
        <Testimonials />
      </main>
      <Footer />
      <AIAssistantButton />
    </>
  );
}

export default Home;
