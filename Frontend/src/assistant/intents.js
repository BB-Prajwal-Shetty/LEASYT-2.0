const INTENT_RULES = [
  ['compare_products', /\b(compare|comparison|versus|vs\.?|difference between)\b/i],
  ['availability', /\b(available|availability|in stock|stock|right now|today)\b/i],
  ['add_to_cart', /\b(add|put|include|save)\b.*\b(cart|basket)\b|\b(cart|basket)\b.*\b(add|put)\b/i],
  ['cart_summary', /\b(my cart|cart contents|cart total|show (?:me )?(?:my )?cart|what(?:'s| is) in (?:(?:my|the) )?cart|items in (?:the )?cart)\b/i],
  ['returns', /\b(return|returning|cancel|cancellation|extend|extension|damage|damaged|refund(?:ed|ing)?)\b/i],
  ['deposit', /\b(deposit|security amount|refundable amount|refund(?:able)? deposit)\b/i],
  ['delivery', /\b(delivery|deliver|shipping|pickup|pick-up|pin ?code|pincode)\b/i],
  ['payment', /\b(payment|pay|upi|phonepe|google pay|paytm|card|cash on delivery|transaction)\b/i],
  ['rental_duration', /\b(how long|duration|inclusive|rental period|number of days)\b/i],
  ['pricing', /\b(how much|price|pricing|cost|costs|estimate|quote|₹|rupees|per day|daily rate)\b/i],
  ['booking', /\b(book(?:ing|ings|ed)|checkout|place an order|orders?|order process|confirmation|reserve)\b|\bhow (?:do|can) (?:i|we|you) book\b|\bhow to book\b/i],
  ['how_it_works', /\b(how does leasyt work|how it works|what is leasyt|what do you do)\b/i],
  ['recommend_products', /\b(recommend|suggest|looking for|find|search|show(?: me)?|browse|want|need|looking to rent|best|top|popular|cheapest|affordable)\b/i],
  ['greeting', /^\s*(hi|hello|hey|good morning|good afternoon|good evening)\b/i],
  ['account_support', /\b(account|sign.?in|log.?in|password|profile|support|help|contact|faq|privacy)\b/i],
];

export function classifyIntent(message) {
  const text = typeof message === 'string' ? message.trim() : '';
  for (const [intent, pattern] of INTENT_RULES) {
    if (pattern.test(text)) return intent;
  }
  if (
    /\b(books?|costumes?|jewell?ery|jewelry|gadgets?|accessories|clothing|outfits?)\b/i.test(text) ||
    /\b(under|below|less than|at most|up to)\s*₹?\s*\d+/i.test(text)
  ) {
    return 'recommend_products';
  }
  return 'knowledge_question';
}
