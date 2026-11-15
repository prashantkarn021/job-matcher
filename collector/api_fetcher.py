import time
import requests

BASE_URL = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs"


def fetch_board(token, retries=3, timeout=15):
	url = BASE_URL.format(token=token)  # Return the list of raw job dicts for one board, or None if it failed.
	for attempt in range(1, retries + 1):
		try:
			response = requests.get(url, params={"content": "true"}, timeout=timeout)
			if response.status_code == 404:
				print(f"[{token}] board not found (404), skipping")
				return None  # wrong token
			response.raise_for_status()
			return response.json()["jobs"]
		except (requests.RequestException, ValueError, KeyError) as err:
			print(f"[{token}] attempt {attempt} failed: {err}")
			time.sleep(2 * attempt)
	return None


if __name__ == "__main__":
	from collector.config_loader import load_tokens

	for token in load_tokens():
		jobs = fetch_board(token)
		if jobs is None:
			print(f"{token}: FAILED")
		else:
			print(f"{token}: {len(jobs)} jobs")
		time.sleep(1)
