#!/bin/bash
# EduPredict Development Server Launcher
# Ensures dependencies, compiles Tailwind CSS and launches Django on 0.0.0.0:3000

if ! python3 -c "import django" 2>/dev/null; then
    if ! command -v pip3 >/dev/null 2>&1; then
        curl -sS https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py && python3 /tmp/get-pip.py --break-system-packages
    fi
    pip3 install -r requirements.txt --break-system-packages
fi

if [ ! -f "./bin/tailwindcss" ]; then
    mkdir -p bin
    curl -sLo bin/tailwindcss https://github.com/tailwindlabs/tailwindcss/releases/latest/download/tailwindcss-linux-x64
    chmod +x bin/tailwindcss
fi

echo "Compiling Tailwind CSS..."
./bin/tailwindcss -i static/css/input.css -o static/css/output.css

echo "Ensuring database schema is up-to-date..."
python3 manage.py migrate --noinput

echo "Starting Django development server on 0.0.0.0:3000..."
exec python3 manage.py runserver 0.0.0.0:3000
