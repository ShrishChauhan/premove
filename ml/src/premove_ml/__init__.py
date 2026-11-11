"""Premove ML track: data builds, baselines and models. Laptop and Kaggle only."""

# Lichess answers some default client user agents with 404. Send a browser one.
# It lives here because this module imports nothing, so Kaggle jobs import it without mlflow.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/141.0 Safari/537.36"
)
