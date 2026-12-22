export const CATEGORIES = {
  books: {
    slug: 'books',
    name: 'Books',
    eyebrow: 'Bengaluru Reading Library',
    description:
      'Browse sample listings for general reading and study. Product descriptions, condition, pricing, and availability are illustrative and not verified.',
    deliveryNote: 'Delivery availability is not connected in this demo',
    sampleDeposit: 300,
    priceStep: 10,
  },
  costumes: {
    slug: 'costumes',
    name: 'Costumes',
    eyebrow: 'Occasion & Festive Wardrobe',
    description:
      'Browse sample occasion-wear listings. Product descriptions, condition, cleaning, sizing, pricing, and availability are illustrative and not verified.',
    deliveryNote: 'Cleaning and delivery services are not connected in this demo',
    sampleDeposit: 1200,
    priceStep: 50,
  },
  jewellery: {
    slug: 'jewellery',
    name: 'Jewellery',
    eyebrow: 'Bridal & Statement Pieces',
    description:
      'Browse sample jewellery listings for festive and occasion styling. Product details, condition, hygiene, pricing, and availability are illustrative and not verified.',
    deliveryNote: 'Product handling and delivery are not connected in this demo',
    sampleDeposit: 1800,
    priceStep: 50,
  },
  gadgets: {
    slug: 'gadgets',
    name: 'Gadgets',
    eyebrow: 'Creator & Everyday Tech',
    description:
      'Browse sample listings for cameras, creator gear, consoles, and projectors. Product specifications, condition, pricing, and availability are illustrative and not verified.',
    deliveryNote: 'Testing, rental protection, and delivery are not connected in this demo',
    sampleDeposit: 2500,
    priceStep: 50,
  },
  accessories: {
    slug: 'accessories',
    name: 'Accessories',
    eyebrow: 'Travel & Lifestyle Essentials',
    description:
      'Browse sample travel and lifestyle accessory listings. Product descriptions, condition, pricing, and availability are illustrative and not verified.',
    deliveryNote: 'Product checks and delivery are not connected in this demo',
    sampleDeposit: 700,
    priceStep: 20,
  },
};

export const CATEGORY_LIST = Object.values(CATEGORIES);

export const PRODUCTS = [
  // -------------------- BOOKS (20) --------------------
  {
    id: 'book-1',
    name: 'Atomic Habits',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 35,
    image: 'https://covers.openlibrary.org/b/id/12886417-L.jpg',
  },
  {
    id: 'book-2',
    name: 'The Psychology of Money',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 35,
    image: 'https://covers.openlibrary.org/b/id/14927094-L.jpg',
  },
  {
    id: 'book-3',
    name: 'Rich Dad Poor Dad',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 30,
    image:
      'https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1757619021i/69571.jpg',
  },
  {
    id: 'book-4',
    name: 'Deep Work',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 40,
    image:
      'https://cdn11.bigcommerce.com/s-igquupw3/images/stencil/1280x1280/products/401898/40677631/9781455586691__65239.1779321683.jpg?c=2',
  },
  {
    id: 'book-5',
    name: 'Ikigai: The Japanese Secret to a Long and Happy Life',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 30,
    image: 'https://covers.openlibrary.org/b/id/8779011-L.jpg',
  },
  {
    id: 'book-6',
    name: 'The Alchemist',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 25,
    image: 'https://covers.openlibrary.org/b/id/15173647-L.jpg',
  },
  {
    id: 'book-7',
    name: 'Think and Grow Rich',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 30,
    image: 'https://covers.openlibrary.org/b/id/12665566-L.jpg',
  },
  {
    id: 'book-8',
    name: 'The 5 AM Club',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 35,
    image:
      'https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1594648564i/53424992.jpg',
  },
  {
    id: 'book-9',
    name: 'The Intelligent Investor',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 55,
    image: 'https://covers.openlibrary.org/b/id/10826961-L.jpg',
  },
  {
    id: 'book-10',
    name: 'Sapiens: A Brief History of Humankind',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 45,
    image: 'https://covers.openlibrary.org/b/id/8594920-L.jpg',
  },
  {
    id: 'book-11',
    name: 'Clean Code',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 85,
    image: 'https://covers.openlibrary.org/b/id/5547794-L.jpg',
  },
  {
    id: 'book-12',
    name: 'Designing Data-Intensive Applications',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 110,
    image: 'https://covers.openlibrary.org/b/id/8434671-L.jpg',
  },
  {
    id: 'book-13',
    name: 'Zero to One',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 40,
    image: 'https://covers.openlibrary.org/b/id/14858425-L.jpg',
  },
  {
    id: 'book-14',
    name: 'The Lean Startup',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 45,
    image:
      'https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1394265182i/12969026.jpg',
  },
  {
    id: 'book-15',
    name: 'Start with Why',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 35,
    image: 'https://covers.openlibrary.org/b/id/8051751-L.jpg',
  },
  {
    id: 'book-16',
    name: 'The Power of Habit',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 40,
    image:
      'https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1545854312i/12609433.jpg',
  },
  {
    id: 'book-17',
    name: 'Meditations by Marcus Aurelius',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 30,
    image: 'https://covers.openlibrary.org/b/id/8231762-L.jpg',
  },
  {
    id: 'book-18',
    name: 'Dune by Frank Herbert',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 50,
    image: 'https://covers.openlibrary.org/b/id/11157826-L.jpg',
  },
  {
    id: 'book-19',
    name: 'The Subtle Art of Not Giving a F*ck',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 35,
    image: 'https://covers.openlibrary.org/b/id/15161037-L.jpg',
  },
  {
    id: 'book-20',
    name: 'Thinking, Fast and Slow',
    category: 'books',
    categoryLabel: 'Books',
    pricePerDay: 50,
    image: 'https://covers.openlibrary.org/b/id/7889800-L.jpg',
  },

  // -------------------- COSTUMES (20) --------------------
  {
    id: 'costume-1',
    name: 'Royal White Sherwani with Red Dupatta',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 950,
    image:
      'https://images.pexels.com/photos/37439727/pexels-photo-37439727.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-2',
    name: 'Grey & Blue Indo-Western Sherwani',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 850,
    image:
      'https://images.pexels.com/photos/13624152/pexels-photo-13624152.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-3',
    name: "Festive Yellow Men's Kurta Set",
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 380,
    image:
      'https://images.pexels.com/photos/29138637/pexels-photo-29138637.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-4',
    name: "Classic Men's Cotton-Silk Kurta",
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 320,
    image:
      'https://images.pexels.com/photos/35542188/pexels-photo-35542188.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-5',
    name: 'Golden Nehru Jacket & Kurta Set',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 520,
    image:
      'https://images.pexels.com/photos/18694185/pexels-photo-18694185.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-6',
    name: 'Royal Red & Gold Bridal Lehenga',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 1450,
    image:
      'https://images.pexels.com/photos/33101418/pexels-photo-33101418.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-7',
    name: 'Blush Pink Embroidered Bridal Lehenga',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 1250,
    image:
      'https://images.pexels.com/photos/13022464/pexels-photo-13022464.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-8',
    name: 'Royal Blue Banarasi Silk Saree',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 580,
    image:
      'https://images.pexels.com/photos/38890438/pexels-photo-38890438.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-9',
    name: 'Kanchipuram Festive Silk Saree',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 620,
    image:
      'https://images.pexels.com/photos/10317106/pexels-photo-10317106.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-10',
    name: 'Traditional Kerala Kasavu Saree',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 420,
    image:
      'https://images.pexels.com/photos/37880418/pexels-photo-37880418.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-11',
    name: 'Royal Purple Flowing Anarkali Suit',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 650,
    image:
      'https://images.pexels.com/photos/34673508/pexels-photo-34673508.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-12',
    name: 'Crimson Bridal Anarkali Dress',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 720,
    image:
      'https://images.pexels.com/photos/1253366/pexels-photo-1253366.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-13',
    name: 'Red Satin High-Slit Evening Gown',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 780,
    image:
      'https://images.pexels.com/photos/34846758/pexels-photo-34846758.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-14',
    name: 'Emerald Green Evening Dress',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 690,
    image:
      'https://images.pexels.com/photos/40096196/pexels-photo-40096196.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-15',
    name: 'Black Sequin Cocktail Party Dress',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 550,
    image:
      'https://images.pexels.com/photos/39424466/pexels-photo-39424466.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-16',
    name: 'Classic Black Tailored Tuxedo',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 890,
    image:
      'https://images.pexels.com/photos/37263534/pexels-photo-37263534.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-17',
    name: 'Navy Blue Formal Two-Piece Suit',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 720,
    image:
      'https://images.pexels.com/photos/34687888/pexels-photo-34687888.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-18',
    name: 'Maroon Velvet Party Blazer',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 490,
    image:
      'https://images.pexels.com/photos/31202761/pexels-photo-31202761.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-19',
    name: "Women's Structured Fashion Blazer",
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 440,
    image:
      'https://images.pexels.com/photos/33401596/pexels-photo-33401596.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'costume-20',
    name: 'Gothic Witch Themed Costume Set',
    category: 'costumes',
    categoryLabel: 'Costumes',
    pricePerDay: 460,
    image:
      'https://images.pexels.com/photos/40225449/pexels-photo-40225449.jpeg?auto=compress&cs=tinysrgb&w=800',
  },

  // -------------------- JEWELLERY (20) --------------------
  {
    id: 'jewellery-1',
    name: 'Traditional Gold Bridal Necklace Set',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 850,
    image:
      'https://images.pexels.com/photos/28347076/pexels-photo-28347076.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-2',
    name: 'Floral Gold Necklace & Earring Combo',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 680,
    image:
      'https://images.pexels.com/photos/29385412/pexels-photo-29385412.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-3',
    name: 'Rose Gold & Diamond Bridal Necklace',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 920,
    image:
      'https://images.pexels.com/photos/3641064/pexels-photo-3641064.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-4',
    name: 'Minimalist Gold Pearl Pendant Necklace',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 220,
    image:
      'https://images.pexels.com/photos/38909336/pexels-photo-38909336.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-5',
    name: 'Diamond-Studded Pearl Choker Necklace',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 540,
    image:
      'https://images.pexels.com/photos/37467312/pexels-photo-37467312.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-6',
    name: 'Classic Freshwater Pearl Strand',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 260,
    image:
      'https://images.pexels.com/photos/29161744/pexels-photo-29161744.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-7',
    name: 'Gold Medallion Chain Necklace',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 280,
    image:
      'https://images.pexels.com/photos/19025993/pexels-photo-19025993.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-8',
    name: 'Sapphire Pendant Gold Chain Necklace',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 340,
    image:
      'https://images.pexels.com/photos/35075669/pexels-photo-35075669.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-9',
    name: 'Silver Heart Pendant Necklace',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 180,
    image:
      'https://images.pexels.com/photos/34349397/pexels-photo-34349397.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-10',
    name: 'Gold Jhumka Earrings with Ruby Accents',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 240,
    image:
      'https://images.pexels.com/photos/29415954/pexels-photo-29415954.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-11',
    name: 'Rose Gold Diamond Drop Earrings',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 310,
    image:
      'https://images.pexels.com/photos/40179577/pexels-photo-40179577.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-12',
    name: 'Pearl & Gold Hoop Earrings',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 190,
    image:
      'https://images.pexels.com/photos/17854910/pexels-photo-17854910.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-13',
    name: 'Triangle Diamond Floral Stud Earrings',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 210,
    image:
      'https://images.pexels.com/photos/37304727/pexels-photo-37304727.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-14',
    name: 'Intricately Woven Gold Bangles Set',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 390,
    image:
      'https://images.pexels.com/photos/40315331/pexels-photo-40315331.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-15',
    name: 'Gold & Stone Festive Bangles',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 320,
    image:
      'https://images.pexels.com/photos/37485318/pexels-photo-37485318.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-16',
    name: 'Gold Leaf-Design Statement Bangle',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 270,
    image:
      'https://images.pexels.com/photos/29385411/pexels-photo-29385411.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-17',
    name: 'Silver Gemstone Tennis Bracelet',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 350,
    image:
      'https://images.pexels.com/photos/266621/pexels-photo-266621.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-18',
    name: 'Emerald-Cut Diamond Statement Ring',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 290,
    image:
      'https://images.pexels.com/photos/29495766/pexels-photo-29495766.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-19',
    name: 'Bridal Maang Tikka & Nath Set',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 420,
    image:
      'https://images.pexels.com/photos/18694202/pexels-photo-18694202.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'jewellery-20',
    name: 'Ethnic Bell Anklets (Payal Pair)',
    category: 'jewellery',
    categoryLabel: 'Jewellery',
    pricePerDay: 160,
    image:
      'https://images.pexels.com/photos/6676687/pexels-photo-6676687.jpeg?auto=compress&cs=tinysrgb&w=800',
  },

  // -------------------- GADGETS (20) --------------------
  {
    id: 'gadget-1',
    name: 'Apple iPad Air M2 & Apple Pencil',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 650,
    image:
      'https://images.pexels.com/photos/16150335/pexels-photo-16150335.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-2',
    name: 'Canon EOS R Mirrorless Camera',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 1450,
    image:
      'https://images.pexels.com/photos/30550462/pexels-photo-30550462.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-3',
    name: 'Canon EOS C50 Cinema Camera (15-35mm)',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 2200,
    image:
      'https://images.pexels.com/photos/39579144/pexels-photo-39579144.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-4',
    name: 'Sony Alpha A7 III Mirrorless Camera',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 1550,
    image:
      'https://images.pexels.com/photos/16471745/pexels-photo-16471745.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-5',
    name: 'Fujifilm X-T5 Mirrorless Camera',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 1350,
    image:
      'https://images.pexels.com/photos/32933556/pexels-photo-32933556.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-6',
    name: 'GoPro Hero Action Camera Kit',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 450,
    image:
      'https://images.pexels.com/photos/12379698/pexels-photo-12379698.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-7',
    name: 'Fujifilm Instax Mini Instant Camera',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 280,
    image:
      'https://images.pexels.com/photos/2438300/pexels-photo-2438300.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-8',
    name: 'Canon EF 50mm f/1.8 Prime Lens',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 320,
    image:
      'https://images.pexels.com/photos/19832748/pexels-photo-19832748.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-9',
    name: 'DJI Mini 4 Pro Drone Combo',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 1600,
    image:
      'https://images.pexels.com/photos/35074004/pexels-photo-35074004.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-10',
    name: 'Sony Over-Ear Studio Headphones',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 290,
    image:
      'https://images.pexels.com/photos/14314197/pexels-photo-14314197.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-11',
    name: 'JBL Portable Bluetooth Speaker',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 250,
    image:
      'https://images.pexels.com/photos/18589085/pexels-photo-18589085.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-12',
    name: 'JBL PartyBox Speaker & Dual Mics',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 850,
    image:
      'https://images.pexels.com/photos/20802524/pexels-photo-20802524.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-13',
    name: 'Marshall Portable Bluetooth Speaker',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 420,
    image:
      'https://images.pexels.com/photos/31683433/pexels-photo-31683433.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-14',
    name: 'Full HD Home Theatre Projector',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 620,
    image:
      'https://images.pexels.com/photos/6062806/pexels-photo-6062806.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-15',
    name: 'PlayStation 5 Console & DualSense',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 790,
    image:
      'https://images.pexels.com/photos/33513532/pexels-photo-33513532.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-16',
    name: 'Xbox Series Console & Controller',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 690,
    image:
      'https://images.pexels.com/photos/16776031/pexels-photo-16776031.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-17',
    name: 'Nintendo Switch Handheld Console',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 520,
    image:
      'https://images.pexels.com/photos/34482311/pexels-photo-34482311.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-18',
    name: 'Apple Watch Smartwatch',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 380,
    image:
      'https://images.pexels.com/photos/14691505/pexels-photo-14691505.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-19',
    name: 'Studio Condenser Microphone Kit',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 360,
    image:
      'https://images.pexels.com/photos/7158591/pexels-photo-7158591.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'gadget-20',
    name: 'Amazon Kindle E-Reader',
    category: 'gadgets',
    categoryLabel: 'Gadgets',
    pricePerDay: 180,
    image:
      'https://images.pexels.com/photos/11660268/pexels-photo-11660268.jpeg?auto=compress&cs=tinysrgb&w=800',
  },

  // -------------------- ACCESSORIES (20) --------------------
  {
    id: 'accessory-1',
    name: 'Brown Leather Travel Backpack',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 240,
    image:
      'https://images.pexels.com/photos/25860811/pexels-photo-25860811.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-2',
    name: 'Padded DSLR Camera Backpack',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 320,
    image:
      'https://images.pexels.com/photos/41045418/pexels-photo-41045418.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-3',
    name: 'Minimalist Brown Leather Handbag',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 260,
    image:
      'https://images.pexels.com/photos/23223838/pexels-photo-23223838.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-4',
    name: 'Canvas & Leather Everyday Tote Bag',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 180,
    image:
      'https://images.pexels.com/photos/35685402/pexels-photo-35685402.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-5',
    name: 'Heritage Leather Weekender Duffel Bag',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 390,
    image:
      'https://images.pexels.com/photos/1058959/pexels-photo-1058959.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-6',
    name: 'Herschel Canvas Duffel Travel Bag',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 290,
    image:
      'https://images.pexels.com/photos/9582664/pexels-photo-9582664.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-7',
    name: 'Hard-Shell Travel Trolley Suitcase',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 340,
    image:
      'https://images.pexels.com/photos/17290869/pexels-photo-17290869.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-8',
    name: 'Brown Leather Laptop Sleeve Bag',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 190,
    image:
      'https://images.pexels.com/photos/21391562/pexels-photo-21391562.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-9',
    name: 'Black Leather Executive Briefcase',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 310,
    image:
      'https://images.pexels.com/photos/35633111/pexels-photo-35633111.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-10',
    name: 'Crossbody Leather Messenger Bag',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 220,
    image:
      'https://images.pexels.com/photos/27204288/pexels-photo-27204288.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-11',
    name: 'Quilted Black Evening Clutch Bag',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 210,
    image:
      'https://images.pexels.com/photos/978665/pexels-photo-978665.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-12',
    name: 'Classic Ray-Ban Aviator Sunglasses',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 160,
    image:
      'https://images.pexels.com/photos/249210/pexels-photo-249210.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-13',
    name: 'Round Black Frame Sunglasses',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 140,
    image:
      'https://images.pexels.com/photos/40474279/pexels-photo-40474279.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-14',
    name: 'Stainless Steel Chronograph Watch',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 420,
    image:
      'https://images.pexels.com/photos/36526490/pexels-photo-36526490.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-15',
    name: 'Vintage Leather Strap Analog Watch',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 280,
    image:
      'https://images.pexels.com/photos/33339070/pexels-photo-33339070.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-16',
    name: 'Brown Leather Bifold Wallet',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 120,
    image:
      'https://images.pexels.com/photos/13225343/pexels-photo-13225343.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-17',
    name: 'Embossed Black Leather Formal Belt',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 110,
    image:
      'https://images.pexels.com/photos/35336352/pexels-photo-35336352.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-18',
    name: 'Professional Camera Tripod Stand',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 230,
    image:
      'https://images.pexels.com/photos/38107168/pexels-photo-38107168.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-19',
    name: 'Circular Polarising Camera Lens Filter',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 150,
    image:
      'https://images.pexels.com/photos/39442458/pexels-photo-39442458.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
  {
    id: 'accessory-20',
    name: 'K&F Concept Camera Gear Shoulder Bag',
    category: 'accessories',
    categoryLabel: 'Accessories',
    pricePerDay: 260,
    image:
      'https://images.pexels.com/photos/39969389/pexels-photo-39969389.jpeg?auto=compress&cs=tinysrgb&w=800',
  },
];