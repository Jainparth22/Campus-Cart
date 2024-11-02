import os

from ssp import create_app

app = create_app()

if __name__ == '__main__':
    # Local use only: debug is off and only this computer can connect unless you say otherwise.
    app.run(host=os.environ.get('HOST', '127.0.0.1'),
            port=int(os.environ.get('PORT', '8080')),
            debug=os.environ.get('FLASK_DEBUG') == '1')
