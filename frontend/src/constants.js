// Lists shared by several pages (they match the server's allowed values)
export const WALLET_CATEGORIES = ["Savings", "Emergency", "Rent", "Bills", "Education", "Travel", "Investment", "Other"];
export const BENEFICIARY_CATEGORIES = ["Family", "Personal", "Rent", "Utilities", "Education", "Bills", "Other"];

export const CATEGORY_COLOURS = {
  Savings: "#16a34a", Emergency: "#ea580c", Rent: "#0b9cf5", Bills: "#9333ea", Education: "#0d9488",
  Travel: "#db2777", Investment: "#7c3aed", Other: "#64748b", Family: "#e11d48", Personal: "#2563eb", Utilities: "#ca8a04",
  Salary: "#0b9cf5", Transfer: "#475569", Wallet: "#64748b",
};

// Common Nigerian banks and their CBN bank codes
export const BANKS = [
  { code: "044", name: "Access Bank" },
  { code: "023", name: "Citibank" },
  { code: "050", name: "Ecobank" },
  { code: "070", name: "Fidelity Bank" },
  { code: "011", name: "First Bank" },
  { code: "214", name: "FCMB" },
  { code: "058", name: "GTBank" },
  { code: "030", name: "Heritage Bank" },
  { code: "082", name: "Keystone Bank" },
  { code: "50211", name: "Kuda" },
  { code: "50515", name: "Moniepoint" },
  { code: "999992", name: "OPay" },
  { code: "999991", name: "PalmPay" },
  { code: "076", name: "Polaris Bank" },
  { code: "221", name: "Stanbic IBTC" },
  { code: "232", name: "Sterling Bank" },
  { code: "032", name: "Union Bank" },
  { code: "033", name: "UBA" },
  { code: "035", name: "Wema Bank" },
  { code: "057", name: "Zenith Bank" },
];

// Colours a wallet card can have (chosen when creating the wallet)
export const WALLET_COLOURS = ["#0b9cf5", "#16a34a", "#ea580c", "#9333ea", "#db2777", "#0d9488"];

// A wallet's colour: the one the user chose, or its category's colour
export const walletColour = (w) => w.accentColor || CATEGORY_COLOURS[w.category] || "#64748b";
