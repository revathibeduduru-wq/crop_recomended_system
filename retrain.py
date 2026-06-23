python -c "
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
import joblib

data = pd.read_csv('crop_recommendation.csv', on_bad_lines='skip')
print('Dataset shape:', data.shape)

X = data.drop('label', axis=1)
y = data['label']

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
model = RandomForestClassifier(n_estimators=200, random_state=42)
model.fit(X_train, y_train)
print('Accuracy:', round(model.score(X_test, y_test)*100, 2), '%')
joblib.dump(model, 'model.pkl')
print('Model saved!')
"