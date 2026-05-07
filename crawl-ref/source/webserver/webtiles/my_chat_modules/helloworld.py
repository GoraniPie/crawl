from webtiles.process_handler import chat_command

@chat_command("/hello")
def say_hello(handler, source, remainder):
    handler.handle_notification(source, "Hello World Test asdf")