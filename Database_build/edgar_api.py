import requests

headers = {
    "User-Agent": "Warren warrenwinarko@gmail.com"
}

url = "https://data.sec.gov/submissions/CIK0000320193.json"
response = requests.get(url, headers=headers)

data = response.json()
print(data)
print(data["name"])
print(data["filings"]["recent"]["form"][:10])


