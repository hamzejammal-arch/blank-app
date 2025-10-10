"""
bulk_vote.py
Usage: python bulk_vote.py
Edit the variables in the CONFIG section before running.
"""

import time
import random
import csv
import sys
from pathlib import Path

import pandas as pd
from selenium import webdriver
from selenium.common.exceptions import (
    NoSuchElementException,
    ElementClickInterceptedException,
    WebDriverException,
)
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service as ChromeService
from webdriver_manager.chrome import ChromeDriverManager

# ---------------- CONFIG ----------------
EXCEL_FILE = "emails.xlsx"           # path to your Excel file
SHEET_NAME = 0                       # sheet name or index
EMAIL_COL = "email"                  # column header that contains emails
URL = "https://example.com/vote"     # target page URL
# Selectors: update these to match the website's HTML. They can be CSS selectors or XPaths.
EMAIL_SELECTOR = "input#email"       # example CSS selector for the email input
VOTE_BUTTON_SELECTOR = "button#vote" # example CSS selector for the vote button
HEADLESS = False                     # True to run Chrome headless (not recommended for CAPTCHAs)
MIN_DELAY = 3                        # minimum seconds between submissions
MAX_DELAY = 8                        # maximum seconds between submissions
MAX_RETRIES = 2                      # how many times to retry a failed attempt
OUTPUT_LOG = "vote_results.csv"      # CSV with results
# ----------------------------------------

def random_sleep():
    t = random.uniform(MIN_DELAY, MAX_DELAY)
    print(f"Sleeping {t:.1f}s ...")
    time.sleep(t)

def find_element(driver, selector):
    """
    Try to locate element using CSS selector first, then XPath if it starts with '//' or '/'. 
    You can change strategy as needed.
    """
    try:
        if selector.strip().startswith("/") or selector.strip().startswith("("):
            return driver.find_element(By.XPATH, selector)
        else:
            return driver.find_element(By.CSS_SELECTOR, selector)
    except NoSuchElementException:
        return None

def submit_email(driver, email):
    # locate email input
    email_input = find_element(driver, EMAIL_SELECTOR)
    if not email_input:
        raise NoSuchElementException(f"Email input not found using selector: {EMAIL_SELECTOR}")
    # clear and type
    email_input.clear()
    email_input.send_keys(email)
    # optionally press Enter if the form supports it
    # email_input.send_keys(Keys.ENTER)

    # locate button and click
    vote_btn = find_element(driver, VOTE_BUTTON_SELECTOR)
    if not vote_btn:
        raise NoSuchElementException(f"Vote button not found using selector: {VOTE_BUTTON_SELECTOR}")

    try:
        vote_btn.click()
    except ElementClickInterceptedException:
        # try JavaScript click as fallback
        driver.execute_script("arguments[0].click();", vote_btn)

def main():
    # Check Excel file
    path = Path(EXCEL_FILE)
    if not path.exists():
        print(f"Excel file not found: {EXCEL_FILE}")
        sys.exit(1)

    # Load emails
    try:
        df = pd.read_excel(EXCEL_FILE, sheet_name=SHEET_NAME, engine="openpyxl")
    except Exception as e:
        print("Failed to read Excel:", e)
        sys.exit(1)

    if EMAIL_COL not in df.columns:
        print(f"Column '{EMAIL_COL}' not found in Excel. Available: {list(df.columns)}")
        sys.exit(1)

    emails = df[EMAIL_COL].dropna().astype(str).tolist()
    if not emails:
        print("No emails found.")
        sys.exit(1)

    # Setup WebDriver
    options = webdriver.ChromeOptions()
    if HEADLESS:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = webdriver.Chrome(service=ChromeService(ChromeDriverManager().install()), options=options)

    results = []
    try:
        for idx, email in enumerate(emails, start=1):
            print(f"\n[{idx}/{len(emails)}] Processing: {email}")
            success = False
            error_msg = ""
            for attempt in range(1, MAX_RETRIES + 2):
                try:
                    driver.get(URL)
                    # optional: wait for page load explicitly
                    time.sleep(2)
                    submit_email(driver, email)
                    # short wait to let result page/process complete
                    time.sleep(2)

                    # BASIC success heuristic: check if the page shows a success message
                    # You should adapt this to the site's behavior:
                    # e.g. check for a "Thank you" element, URL change, or absence of error messages.
                    if "thank" in driver.page_source.lower() or "success" in driver.page_source.lower():
                        success = True
                        print("Likely success (found 'thank' or 'success' text).")
                    else:
                        # not conclusively successful — but many sites don't show text. Consider checking cookies, URL, or other elements.
                        success = True  # assume success unless you need stricter validation
                        print("Submitted — no explicit success text found; assuming success. (You can change this behavior.)")

                    break
                except Exception as e:
                    error_msg = str(e)
                    print(f"Attempt {attempt} failed: {error_msg}")
                    if attempt < MAX_RETRIES + 1:
                        backoff = 2 ** attempt
                        print(f"Retrying after {backoff}s ...")
                        time.sleep(backoff)
                    else:
                        print("Max retries reached for this email.")
                # end attempt loop

            results.append({
                "email": email,
                "success": success,
                "error": error_msg,
            })

            # Save partial results every iteration (so you keep progress if script stops)
            with open(OUTPUT_LOG, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=["email", "success", "error"])
                writer.writeheader()
                writer.writerows(results)

            # wait between submissions to mimic human behavior
            random_sleep()

    finally:
        driver.quit()
        print(f"\nDone. Results logged to {OUTPUT_LOG}")

if __name__ == "__main__":
    main()
