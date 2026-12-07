.PHONY: install train test run stream-up stream-events clean

install:
	python -m pip install -e '.[dev]'

train:
	python -m scripts.train_model --rows 30000 --seed 42

test:
	pytest -q

run:
	uvicorn app.main:app --reload

stream-up:
	docker compose up --build

stream-events:
	python -m scripts.publish_demo_events --rows 100 --delay-ms 30

clean:
	rm -f models/*.joblib models/*.json data/*.db data/*.db-shm data/*.db-wal
