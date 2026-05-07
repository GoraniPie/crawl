import os
import glob
import time
import shutil
import signal
import tornado.gen
from webtiles import config
from webtiles import ws_handler as ph
from webtiles.process_handler import chat_command

@chat_command("/rewind")
@tornado.gen.coroutine
def rewind_turn(handler, source, remainder):
    handler.handle_notification(source, "Rewinding time...")
    
    receiver = handler.get_primary_receiver()
    if not receiver:
        return
        
    game_id = receiver.game_id

    # find the most recent snapshot in tmpfs
    tmpfs_dir = "/dev/shm/"
    pattern = os.path.join(tmpfs_dir, f"{source}_turn_*.cs")
    snapshots = glob.glob(pattern)
    
    if not snapshots:
        receiver.send_message("chat", content="No snapshots found!")
        return
    
    # 1. Hide the death from listeners so they aren't kicked out
    spectators = [w for w in handler._receivers if w != receiver]
    handler._receivers = set()
    
    # 2. Suppress the default _on_crawl_end lobby kick
    def silent_end_callback():
        receiver.process = None
        if config.get('dgl_mode'):
            ph.remove_in_lobbys(handler)
            ph.update_global_status()
        receiver.try_cleanup()
        
    handler.end_callback = silent_end_callback
    
    # send SIGHUP
    if handler.process:
        handler._skip_snapshot_cleanup = True
        handler.process.send_signal(signal.SIGHUP)
        
    # wait until p ends
    while handler.conn:
        yield tornado.gen.sleep(0.1)
        
    # get the save path
    source_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
    save_dir = os.path.join(source_dir, "saves")
    save_path = os.path.join(save_dir, f"{source}.cs")
    '''
    # delete new save and any lock files left behind by SIGHUP
    for f in glob.glob(os.path.join(save_dir, f"{source}.cs*")):
        try:
            os.remove(f)
        except OSError:
            pass'''
        
    def get_turn(filepath):
        base = os.path.basename(filepath)
        parts = base.split('_turn_')
        if len(parts) == 2:
            turn_str = parts[1].replace('.cs', '')
            if turn_str.isdigit():
                return int(turn_str)
        receiver.send_message("chat", content="Snapshot corrupted!")
        return -1
        
    snapshots.sort(key=get_turn, reverse=True)
    latest_snapshot = snapshots[0]
    
    # overwrite save path with latest snapshot
    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    shutil.copy2(latest_snapshot, save_path)
    
    # remove the snapshot we just restored to prevent rewinding to it again
    try:
        os.remove(latest_snapshot)
    except OSError:
        pass
    
    # restart the game for the player
    if not receiver.client_closed:
        receiver.start_crawl(game_id)
        
        # force spectators to watch the new process seamlessly!
        for spec in spectators:
            if not spec.client_closed:
                # spec.watched_game stops matching after watch() triggers stop_watching
                spec.watch(receiver.username)
                
        receiver.send_message("chat", content="Time has rewound successfully!")