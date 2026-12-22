# Legacy Streamlit interface

This is the original Twiggy Genie UI, kept for reference only. The React app at the repository
root is the product's interface now. This file is not maintained: the API now returns
`allergens` as a list and the eval token as `token` (with `access_token` kept), so parts of
this screen may display differently.

    pip install -r legacy/streamlit/requirements.txt
    set TWIGGY_API_URL=http://127.0.0.1:8000
    streamlit run legacy/streamlit/streamlit_app.py
