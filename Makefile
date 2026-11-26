.PHONY: install demo test dashboard assets frontend
install:   ; pip install -r requirements.txt
demo:      ; python -m mention_gap.cli demo
test:      ; python -m pytest -q
dashboard: ; python -m mention_gap.cli dashboard
assets:    ; python -m mention_gap.cli assets
frontend:  ; cd frontend && npm install && npm run build
