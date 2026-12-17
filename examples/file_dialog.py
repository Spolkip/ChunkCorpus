import threading
import time

import webview

def background_task():
    time.sleep(2)
    print("Trying to open dialog...")
    try:
        window = webview.windows[0]
        result = window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False)
        print("Result:", result)
    except Exception as e:
        print("Error:", e)
    
    time.sleep(2)
    print("Trying to open save dialog...")
    try:
        window = webview.windows[0]
        result = window.create_file_dialog(webview.FileDialog.SAVE, save_filename='test.txt')
        print("Result:", result)
    except Exception as e:
        print("Error:", e)
        
    time.sleep(1)
    window.destroy()

if __name__ == "__main__":
    webview.create_window("Test", html="<h1>Test</h1>")
    threading.Thread(target=background_task, daemon=True).start()
    webview.start()
