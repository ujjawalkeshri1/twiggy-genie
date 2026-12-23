/**
 * Photography. The official dataset has no image fields, so pictures are illustrative:
 * one photo per dish family (46) and per cuisine (8), chosen deterministically.
 * Names, prices, ratings and availability always come from the backend.
 */
const BASE = "/images/food";

export const HERO_IMAGE = `${BASE}/hero.jpg`;
export const AUTH_IMAGE = `${BASE}/auth.jpg`;

function slug(text: string): string {
  return text
    .toLowerCase()
    .replace(/\((combo|large|regular|special)\)/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

const DISH_SLUGS = new Set([
  "aloo-paratha",
  "bhel-puri",
  "butter-chicken",
  "chettinad-chicken",
  "chicken-kathi-roll",
  "chilli-paneer",
  "chocolate-brownie",
  "chole-bhature",
  "crab-masala",
  "dabeli",
  "dal-makhani",
  "egg-biryani",
  "egg-fried-rice",
  "fish-fry",
  "fruit-custard",
  "grilled-chicken-bowl",
  "gulab-jamun",
  "hyderabadi-chicken-biryani",
  "idli-sambar",
  "jeera-rice",
  "kadai-paneer",
  "kung-pao-chicken",
  "lemon-rice",
  "masala-dosa",
  "medu-vada",
  "millet-khichdi",
  "mutton-biryani",
  "mysore-masala-dosa",
  "paneer-biryani",
  "paneer-butter-masala",
  "paneer-tikka-salad",
  "pani-puri",
  "pav-bhaji",
  "peanut-chikki",
  "prawn-curry",
  "quinoa-salad",
  "rasmalai",
  "rava-upma",
  "rogan-josh",
  "schezwan-fried-rice",
  "sprouts-chaat",
  "vada-pav",
  "veg-dum-biryani",
  "veg-hakka-noodles",
  "veg-manchurian",
  "veg-thali-coastal",
]);

const CUISINE_SLUGS = new Set([
  "south-indian",
  "north-indian",
  "chinese",
  "biryani",
  "street-food",
  "healthy",
  "seafood",
  "desserts",
]);

/** Signature dishes per cuisine, used to give restaurants of one cuisine different covers. */
const CUISINE_DISHES: Record<string, string[]> = {
  "south-indian": ["masala-dosa", "idli-sambar", "medu-vada", "mysore-masala-dosa", "lemon-rice"],
  "north-indian": [
    "paneer-butter-masala",
    "dal-makhani",
    "chole-bhature",
    "butter-chicken",
    "aloo-paratha",
  ],
  chinese: ["veg-hakka-noodles", "chilli-paneer", "schezwan-fried-rice", "veg-manchurian"],
  biryani: ["hyderabadi-chicken-biryani", "veg-dum-biryani", "paneer-biryani", "mutton-biryani"],
  "street-food": ["pav-bhaji", "pani-puri", "bhel-puri", "vada-pav", "dabeli"],
  healthy: ["quinoa-salad", "paneer-tikka-salad", "millet-khichdi", "sprouts-chaat"],
  seafood: ["prawn-curry", "fish-fry", "veg-thali-coastal", "crab-masala"],
  desserts: ["gulab-jamun", "rasmalai", "fruit-custard", "chocolate-brownie"],
};

export function cuisineImage(cuisine: string): string {
  const key = slug(cuisine);
  return `${BASE}/cuisine-${CUISINE_SLUGS.has(key) ? key : "street-food"}.jpg`;
}

export function dishImage(name: string, cuisine?: string): string {
  const key = slug(name);
  if (DISH_SLUGS.has(key)) return `${BASE}/dish-${key}.jpg`;
  return cuisineImage(cuisine ?? "");
}

export function restaurantImage(restaurant: { id: string; cuisine: string }): string {
  const options = CUISINE_DISHES[slug(restaurant.cuisine)];
  const number = Number(restaurant.id.replace(/\D/g, "")) || 0;
  const pick = options?.[number % options.length];
  return pick ? `${BASE}/dish-${pick}.jpg` : cuisineImage(restaurant.cuisine);
}
