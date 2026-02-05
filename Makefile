.PHONY: setup test-unit test-integration test-e2e stress-test sla-check run-all clean

# Variables
APP_PORT=8080
REDIS_URL=redis://localhost:6379

setup:
	pip install -r requirements.txt
	docker-compose build

test-unit:
	pytest tests/unit/

test-integration:
	docker-compose up -d redis member_data prediction offer
	# Clear redis before starting
	docker exec -it $$(docker ps -qf "name=redis") redis-cli flushall
	pytest tests/integration/

# Start app manually
start-app:
	@echo "Starting Orchestrator in background..."
	export REDIS_URL=$(REDIS_URL); \
	nohup uvicorn solution.app.main:app --port $(APP_PORT) --loop auto --http httptools > app.log 2>&1 & echo $$! > .app.pid
	@sleep 3
	@echo "Orchestrator is up (PID: $$(cat .app.pid))"

test-e2e:
	# Starts everything and runs end-to-end checks
	docker-compose up -d
	sleep 5
	$(MAKE) start-app
	pytest tests/e2e/
	$(MAKE) stop-app

stress-test:
	# Does the 4,300 row streamer burst
	@echo "Running 4,300 Row Streamer Stress Test..."
	python solution/app/stream/csv_streamer.py
	$(MAKE) sla-check

sla-check:
	# Queries the internal metrics for SLA validation
	python scripts/check_sla.py
	python scripts/analyze_performance.py

stop-app:
	@echo "Stopping Orchestrator..."
	# Try the standard PID kill first
	@if [ -f .app.pid ]; then kill $$(cat .app.pid) || taskkill //F //PID $$(cat .app.pid) && rm .app.pid; fi
	# Failsafe: kill any uvicorn process on port 5000 if PID file failed
	@-netstat -ano | findstr :$(APP_PORT) | awk '{print $$5}' | xargs -r taskkill //F //PID 2>/dev/null

run-all: setup test-unit test-e2e stress-test sla-check
	@echo "All tests passed. System is production-ready."

clean:
	docker-compose down
	$(MAKE) stop-app
	find . -type d -name "__pycache__" -exec rm -rf {} +
	rm -f app.log .app.pid

