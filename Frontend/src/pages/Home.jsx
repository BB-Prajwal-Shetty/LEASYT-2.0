import Header from '../components/Header';
import Hero from '../components/Hero';
import CategoryGrid from '../components/CategoryGrid';
import ProductSection from '../components/ProductSection';
import DeliveryBanner from '../components/DeliveryBanner';
import WhyChoose from '../components/WhyChoose';
import Testimonials from '../components/Testimonials';
import Footer from '../components/Footer';
import AIAssistantButton from '../components/AIAssistantButton';

const popularProducts = [
  {
    id: 'gadget-2',
    name: 'Canon EOS R50 Mirrorless Camera',
    category: 'Gadgets',
    price: 499,
    rating: 4.8,
    image: 'https://images.unsplash.com/photo-1516035069371-29a1b244cc32?w=400&q=80',
    badge: 'Popular',
  },
  {
    id: 'costume-9',
    name: 'Traditional Silk Saree Set',
    category: 'Costumes',
    price: 299,
    rating: 4.6,
    image: 'https://images.unsplash.com/photo-1610030469983-98e550d6193c?w=400&q=80',
  },
  {
    id: 'book-1',
    name: 'Atomic Habits — James Clear',
    category: 'Books',
    price: 29,
    rating: 4.9,
    image: 'https://images.unsplash.com/photo-1544947950-fa07a98d237f?w=400&q=80',
  },
  {
    id: 'jewellery-4',
    name: 'Statement Pearl Necklace',
    category: 'Jewellery',
    price: 149,
    rating: 4.5,
    image: 'https://images.unsplash.com/photo-1599643478518-a784e5dc4c8f?w=400&q=80',
  },
];

const featuredProducts = [
  {
    id: 'gadget-9',
    name: 'DJI Mini 3 Pro Drone',
    category: 'Gadgets',
    price: 899,
    rating: 4.7,
    image: 'https://images.unsplash.com/photo-1473968512647-3e447244af8f?w=400&q=80',
    badge: 'Featured',
  },
  {
    id: 'accessory-3',
    name: 'Designer Clutch Bag',
    category: 'Accessories',
    price: 99,
    rating: 4.4,
    image: 'https://images.unsplash.com/photo-1566150905458-1bf1fc113f0d?w=400&q=80',
  },
  {
    id: 'accessory-15',
    name: 'Vintage Leather Watch',
    category: 'Accessories',
    price: 79,
    rating: 4.3,
    image: 'https://images.unsplash.com/photo-1524592094714-0f0654e20314?w=400&q=80',
  },
  {
    id: 'costume-18',
    name: 'Superhero Costume — Adult',
    category: 'Costumes',
    price: 199,
    rating: 4.6,
    image: 'https://images.unsplash.com/photo-1608889825146-c3453d4147c7?w=400&q=80',
  },
];

const recentProducts = [
  {
    id: 'gadget-5',
    name: 'Sony WH-1000XM5 Headphones',
    category: 'Gadgets',
    price: 249,
    rating: 4.9,
    image: 'https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=400&q=80',
    badge: 'New',
  },
  {
    id: 'jewellery-14',
    name: 'Gold-Plated Bangle Set',
    category: 'Jewellery',
    price: 129,
    rating: 4.5,
    image: 'https://images.unsplash.com/photo-1573408301185-9146fe634ad0?w=400&q=80',
  },
  {
    id: 'book-2',
    name: 'The Psychology of Money',
    category: 'Books',
    price: 25,
    rating: 4.8,
    image: 'https://images.unsplash.com/photo-1589829085413-56de8ae18c73?w=400&q=80',
  },
  {
    id: 'accessory-13',
    name: 'Polarized Sunglasses',
    category: 'Accessories',
    price: 59,
    rating: 4.2,
    image: 'https://images.unsplash.com/photo-1572635196237-14b3f281503f?w=400&q=80',
  },
];

function Home() {
  return (
    <>
      <Header />
      <main className="main-content">
        <Hero />
        <CategoryGrid />
        <ProductSection
          title="Popular Rentals"
          subtitle="Most rented products this week"
          products={popularProducts}
        />
        <ProductSection
          title="Featured Products"
          subtitle="Handpicked items worth exploring"
          products={featuredProducts}
          muted
        />
        <DeliveryBanner />
        <ProductSection
          title="Recently Added"
          subtitle="Fresh arrivals ready to rent"
          products={recentProducts}
        />
        <WhyChoose />
        <Testimonials />
      </main>
      <Footer />
      <AIAssistantButton />
    </>
  );
}

export default Home;
