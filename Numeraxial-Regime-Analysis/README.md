# Numeraxial-Regime-Analysis

Data scraping historical data from EODHD API and performing regime change
analysis to identify usable indicators.

# Accessing historical price data

The data is stored in a Postgre SQL server hosted on my local machine.

To access the data in the server, I have created a `remote_user` profile which
can be used by any Numeraxial team member. To do so, first open your terminal
and make sure that you have Postgre SQL installed. The following instructions
work for my native OS (MacOS). If you are running a different OS, please refer
to other online guides (although the general procedure is similar).

## Checking that psql is installed

Enter the following command and verify that the output reports a valid psql
version:

`psql --version`

If no error is received, move on to "Logging into psql"; otherwise, continue
below for installation guide.

## Installing PostgreSQL

Ensure that you have homebrew installed and run the following command in
your terminal:

```
brew update
brew install postgresql
```

## Logging into psql

First ensure that psql is running on your machine by entering:

`brew services start postgresql`

Once the server is running, you can access the database using the following
command:

`psql -h numeraxial.duckdns.org -U remote_user -d eod_data`

When prompted for a password, please enter `Numeraxial-Data`.

Future documentation will contain common psql queries for accessing historical
data.
