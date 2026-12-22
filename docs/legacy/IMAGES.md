# Image integration

The official dataset contains no image fields. Twiggy Genie therefore uses deterministic
cuisine and dish-name mappings, not random restaurant assignments.

Local assets live in `frontend/public/images/banners/`:

- `south-indian.jpg`
- `north-indian.jpg`
- `chinese.jpg`
- `biryani.jpg`
- `dessert.jpg`
- `street-food.jpg`

Assets are downloaded from Unsplash image URLs and are used only as category
representations. The application never substitutes a photo for restaurant/dish facts,
ratings or availability. Unknown categories fall back to `street-food.jpg`.

Restaurant and dish IDs remain authoritative in the database. Images are presentation
only and can be replaced with licensed branded assets if supplied later.
