
import joblib

# Load trained AI model
model = joblib.load("models/nova_model.joblib")

nova_names = {
    1: "Group 1 - Unprocessed or Minimally Processed",
    2: "Group 2 - Processed Culinary Ingredients",
    3: "Group 3 - Processed Foods",
    4: "Group 4 - Ultra-Processed Foods"
}

print("===================================")
print("       NUTRISCAN NOVA AI TEST")
print("===================================")

while True:

    ingredients = input(
        "\nEnter product ingredients (or type exit): "
    )

    if ingredients.lower() == "exit":
        print("Testing completed!")
        break

    if not ingredients.strip():
        print("Please enter ingredient information.")
        continue

    # Predict NOVA group
    prediction = model.predict([ingredients])[0]

    print("\nAI PREDICTION:")
    print(nova_names[int(prediction)])
    print("-----------------------------------")
