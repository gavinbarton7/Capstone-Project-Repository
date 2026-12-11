# IMPORTANT NOTE

On our local repositories, we used an envoironment file (.env) to connect to our Plaid sandbox. The file looks like this:

    Local SQLite Database
    DB_PATH=./database/cache_money.db

    Plaid API Credentials
    PLAID_CLIENT_ID=(redacted)
    PLAID_SECRET=(redacted)
    PLAID_ENV=sandbox

Since this repository is public for anyone to see, not just us and Dr. Shah, in the insterest of protecting our Plaid sandbox from being accessed by outside users, we decided to not put our .env file with the Plaid Client ID and Plaid secret here in the repository. However, you can run this application yourself if you create your own Plaid sandbox and create and environment file using the same format shown about