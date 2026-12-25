
import pandas as pd
import joblib

from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix
)

# 1. Load dataset
df = pd.read_csv("dataset/nova_training_data.csv")

# 2. Select input and target
X = df["ingredients"].fillna("").astype(str)
y = df["nova_group"].astype(int)

print("TOTAL PRODUCTS:", len(df))

# 3. Stratified train/test split
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=42,
    stratify=y
)

print("\nTRAINING PRODUCTS:", len(X_train))
print("TESTING PRODUCTS:", len(X_test))

# 4. Create AI model pipeline
model = Pipeline([
    ("tfidf", TfidfVectorizer(
        lowercase=True,
        ngram_range=(1, 2),
        max_features=5000,
        sublinear_tf=True
    )),
    ("classifier", LogisticRegression(
        max_iter=1000,
        class_weight="balanced",
        random_state=42
    ))
])

# 5. Train model
print("\nTraining NOVA model...")
model.fit(X_train, y_train)

# 6. Predict test data
predictions = model.predict(X_test)

# 7. Evaluate model
print("\n========== MODEL RESULTS ==========")

accuracy = accuracy_score(y_test, predictions)
print("\nAccuracy:", round(accuracy * 100, 2), "%")

print("\nCLASSIFICATION REPORT:")
print(classification_report(
    y_test,
    predictions,
    labels=[1, 2, 3, 4],
    zero_division=0
))

print("\nCONFUSION MATRIX:")
print(confusion_matrix(
    y_test,
    predictions,
    labels=[1, 2, 3, 4]
))

# 8. Save trained model
joblib.dump(model, "models/nova_model.joblib")

print("\nMODEL SAVED SUCCESSFULLY!")
print("File: models/nova_model.joblib")
