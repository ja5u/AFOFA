// Only the decorative paper and cargo labels. Real results always come from the API.
function label(product_id: string, name: string, starting_price_label: string,
               free_trial: boolean | null, free_version: boolean | null) {
  return {
    identity: { product_id, name },
    category: "360 Degree Feedback",
    pricing: { starting_price_label, free_trial, free_version },
  };
}

export const DEMO_PRODUCTS = [
  label("184073", "Bizneo HR", "N/A", true, false),
  label("205015", "Deel", "$5", false, null),
  label("168685", "Factorial", "$8", false, false),
  label("144871", "iSpring LMS", "$3.58", true, false),
  label("158456", "Jotform", "$39", false, true),
  label("9014", "Mitratech Perform", "N/A", false, false),
  label("197968", "Peoplebox", "$7", true, false),
  label("155747", "PerformYard", "$5", false, false),
  label("127434", "Pointerpro", "$109", true, false),
  label("135455", "QuestionPro", "$83", true, true),
  label("128705", "Sage HR", "£4.4", true, false),
  label("480", "UKG Pro", "N/A", false, false),
];

export type DecorationProduct = ReturnType<typeof label>;
