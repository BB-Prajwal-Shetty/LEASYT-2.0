const CATALOGUE_SEARCH_PATTERN =
  /\b(?:(?:books?|costumes?|jewell?ery|jewelry|gadgets?|accessories)\s+available\s+(?:for|to)\s+rent|with\s+(?:at\s+least|min(?:imum)?(?:\s+of)?)\s*-?\d+\s+(?:units?|pieces?|items?|available|in\s+stock))\b|^(?!\s*how\s+much\b).*\b(?:under|below|less\s+than|at\s+most|up\s+to|upto)\s*(?:inr|rs\.?|rupees?|₹)?\s*-?\d+(?:\.\d{1,2})?(?:\s*(?:rupees?|rs\.?|inr))?(?:\s*(?:\/\s*day|per\s+day|a\s+day|daily))?|\b(?:find|search(?:\s+for)?|browse|list|show(?:\s+me)?(?:\s+all)?|display|tell\s+me|are\s+there\s+any)\b.*\b(?:books?|costumes?|jewell?ery|jewelry|gadgets?|accessories|cameras?|rentals?|products?|items?)\b/i;

const INTENT_RULES = [
  ['compare_products', /\b(compare|comparison|versus|vs\.?|difference between)\b/i],
  ['add_to_cart', /\b(add|put|include|save)\b.*\b(cart|basket)\b|\b(cart|basket)\b.*\b(add|put)\b/i],
  ['cart_summary', /\b(my cart|cart contents|cart total|show (?:me )?(?:my )?cart|what(?:'s| is) in (?:(?:my|the) )?cart|items in (?:the )?cart)\b/i],
  ['returns', /\b(returns?|returning|cancel(?:ling|led|s)?|cancellations?|extend(?:ed|ing|s)?|extensions?|damages?|damaged|refund(?:s|ed|ing)?)\b/i],
  ['deposit', /\b(deposits?|security amount|refundable amount|refund(?:able)? deposit)\b/i],
  ['delivery', /\b(delivery|deliver|shipping|pickup|pick-up|pin ?code|pincode)\b/i],
  ['payment', /\b(payment|pay|upi|phonepe|google pay|paytm|card|cash on delivery|transaction)\b/i],
  ['rental_duration', /\b(how long|duration|inclusive|rental period|number of days)\b/i],
  ['booking', /\b(book(?:ing|ings|ed)|checkout|place an order|orders?|order process|confirmation|reserve)\b|\bhow (?:do|can) (?:i|we|you) book\b|\bhow to book\b/i],
  ['how_it_works', /\b(how does leasyt work|how it works|what is leasyt|what do you do)\b/i],
  ['recommend_products', CATALOGUE_SEARCH_PATTERN],
  ['availability', /\b(available|availability|in stock|stock|right now|today)\b/i],
  ['pricing', /\b(how much|price|pricing|cost|costs|estimate|quote|₹|rupees|per day|daily rate)\b/i],
  ['account_support', /\b(contact support|customer support|privacy policy|faqs?|reset password|forgot password|sign.?in|log.?in)\b/i],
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
