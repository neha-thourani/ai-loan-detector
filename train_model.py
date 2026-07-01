import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder
import pickle
import os

# Load dataset
df = pd.read_csv('dataset/Loan_default.csv')

# Drop the LoanID column (not useful for prediction)
df = df.drop('LoanID', axis=1)

# Handle missing values
df = df.fillna(df.mode().iloc[0])

# Encode text columns into numbers
le = LabelEncoder()
text_columns = ['Education', 'EmploymentType', 'MaritalStatus', 
                'HasMortgage', 'HasDependents', 'LoanPurpose', 'HasCoSigner']

for col in text_columns:
    df[col] = le.fit_transform(df[col])

# Split data into input (X) and output (y)
X = df.drop('Default', axis=1)
y = df['Default']

# Split into training and testing sets
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

# Train the Random Forest model
model = RandomForestClassifier(n_estimators=100, random_state=42)
model.fit(X_train, y_train)

# Check accuracy
accuracy = model.score(X_test, y_test)
print(f"Model Accuracy: {accuracy * 100:.2f}%")

# Save the model
os.makedirs('model', exist_ok=True)
with open('model/loan_model.pkl', 'wb') as f:
    pickle.dump(model, f)

print("Model saved successfully!")