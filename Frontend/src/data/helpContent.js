import {
  CreditCard,
  HelpCircle,
  RotateCcw,
  ShieldCheck,
  ShoppingBag,
  Truck,
} from 'lucide-react';

export const HELP_CATEGORIES = [
  {
    id: 'rentals',
    label: 'Rentals',
    description: 'Explore the sample catalogue and understand the rental concept.',
    icon: ShoppingBag,
  },
  {
    id: 'bookings',
    label: 'Bookings',
    description: 'Rental dates, cart entries, and the prototype checkout.',
    icon: HelpCircle,
  },
  {
    id: 'payments',
    label: 'Payments',
    description: 'Sample prices and prototype payment choices.',
    icon: CreditCard,
  },
  {
    id: 'deposits',
    label: 'Deposits',
    description: 'How sample deposit estimates are displayed.',
    icon: ShieldCheck,
  },
  {
    id: 'delivery',
    label: 'Delivery',
    description: 'What the Bengaluru delivery preview does and does not confirm.',
    icon: Truck,
  },
  {
    id: 'returns',
    label: 'Returns',
    description: 'Demo lifecycle requests, returns, and refunds.',
    icon: RotateCcw,
  },
  {
    id: 'account',
    label: 'Account support',
    description: 'Local demo sign-in, profile, and privacy details.',
    icon: ShieldCheck,
  },
];

export const FAQS = [
  {
    id: 'faq-how-it-works',
    category: 'rentals',
    categoryLabel: 'Rentals',
    question: 'How does LEASYT work?',
    answer:
      'LEASYT is presented here as a Bengaluru-first rental platform concept. This frontend demo lets you browse sample products, choose rental dates, and review an estimated checkout. It does not submit a real booking or payment.',
  },
  {
    id: 'faq-categories',
    category: 'rentals',
    categoryLabel: 'Rentals',
    question: 'Which product categories can I browse?',
    answer:
      'The demo catalogue includes Books, Costumes, Jewellery, Gadgets, and Accessories. Listings and product details are sample content, not a statement of live inventory.',
  },
  {
    id: 'faq-availability',
    category: 'rentals',
    categoryLabel: 'Rentals',
    question: 'Are the products available to rent right now?',
    answer:
      'Availability is not connected to an inventory service. Product pages and date selections show illustrative information only and cannot confirm that an item is available.',
  },
  {
    id: 'faq-duration',
    category: 'bookings',
    categoryLabel: 'Bookings',
    question: 'How are rental dates and duration calculated?',
    answer:
      'The start and end dates are inclusive. The current interface supports a demo rental period of up to 30 days and displays an estimate using the sample daily price.',
  },
  {
    id: 'faq-cart-dates',
    category: 'bookings',
    categoryLabel: 'Bookings',
    question: 'Can the same product have different rental dates in my cart?',
    answer:
      'Yes. Cart entries with different rental dates are kept separate in this frontend so their quantities, dates, and estimates can be reviewed independently.',
  },
  {
    id: 'faq-account-required',
    category: 'account',
    categoryLabel: 'Account support',
    question: 'Do I need to sign in to use the cart and checkout?',
    answer:
      'The demo requires a local demo account for protected cart, checkout, profile, and order-history pages. This sign-in does not verify a real account or submit a booking.',
  },
  {
    id: 'faq-booking-confirmation',
    category: 'bookings',
    categoryLabel: 'Bookings',
    question: 'Does the confirmation page mean my rental is booked?',
    answer:
      'No. It records a demo order on this device so you can preview the customer journey. No supplier, inventory service, delivery service, or payment provider receives a booking.',
  },
  {
    id: 'faq-prices',
    category: 'payments',
    categoryLabel: 'Payments',
    question: 'Are the displayed rental prices final?',
    answer:
      'Prices and delivery amounts are sample estimates for the prototype. They are not a live quote, and no payment or price guarantee is provided.',
  },
  {
    id: 'faq-payment-methods',
    category: 'payments',
    categoryLabel: 'Payments',
    question: 'Which payment options can I select?',
    answer:
      'The prototype offers UPI, card, cash, PhonePe, Google Pay, and Paytm as selectable demo preferences. No payment app opens and no payment is requested or processed.',
  },
  {
    id: 'faq-security-deposit',
    category: 'deposits',
    categoryLabel: 'Deposits',
    question: 'What does the sample security deposit mean?',
    answer:
      'It is an illustrative amount shown separately from rental charges. The frontend does not collect a deposit, hold funds, or create a real deposit obligation.',
  },
  {
    id: 'faq-deposit-refund',
    category: 'deposits',
    categoryLabel: 'Deposits',
    question: 'When will a deposit be returned?',
    answer:
      'No deposit is collected in this demo, so no deposit refund or release can occur. Actual eligibility and timing would need to be established for a live service.',
  },
  {
    id: 'faq-delivery',
    category: 'delivery',
    categoryLabel: 'Delivery',
    question: 'Does the Bengaluru PIN-code check confirm delivery?',
    answer:
      'No. The prototype checks a limited Bengaluru-style PIN-code format, but it does not check serviceability, arrange delivery, or confirm a delivery window.',
  },
  {
    id: 'faq-cancellation',
    category: 'returns',
    categoryLabel: 'Returns',
    question: 'Can I cancel or extend a demo order?',
    answer:
      'An eligible order detail page can record one local cancellation, extension, or return request for demonstration. The action does not change a real booking, rental dates, prices, or service status.',
  },
  {
    id: 'faq-return',
    category: 'returns',
    categoryLabel: 'Returns',
    question: 'How do returns and pickup work?',
    answer:
      'Returns and pickup are not connected to a service. A demo return request is only a locally saved interface state; it does not arrange a handover or pickup.',
  },
  {
    id: 'faq-damage',
    category: 'returns',
    categoryLabel: 'Returns',
    question: 'What happens if an item is damaged?',
    answer:
      'The frontend does not process rentals, inspections, or damage claims. No damage fee or outcome is defined by this prototype.',
  },
  {
    id: 'faq-profile',
    category: 'account',
    categoryLabel: 'Account support',
    question: 'Where are my profile and order details saved?',
    answer:
      'Demo profile, cart, and order information is saved in browser storage on this device. See the Privacy Policy for details and limitations.',
  },
  {
    id: 'faq-password-help',
    category: 'account',
    categoryLabel: 'Account support',
    question: 'Can I reset my password?',
    answer:
      'There is no password-reset service or email delivery in this demo. The password-help page explains the local prototype behavior.',
  },
  {
    id: 'faq-government-id',
    category: 'account',
    categoryLabel: 'Account support',
    question: 'Is my government ID uploaded or verified?',
    answer:
      'No. An optional file picker in checkout validates basic file metadata in the page only. The file is not uploaded or saved with the order, and identity is not verified. Avoid selecting real identity documents.',
  },
  {
    id: 'faq-contact',
    category: 'account',
    categoryLabel: 'Account support',
    question: 'How can I contact LEASYT?',
    answer:
      'The Contact page lists the email address and phone number already shown in this project. Its web form is a demonstration and does not send messages.',
  },
];
