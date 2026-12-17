"""Technical details stay in local JSON files, outside the user interface."""
from datetime import datetime, timezone
from pathlib import Path
import traceback
from uuid import uuid4
from drawing_common import write_json

DEBUG = Path(__file__).resolve().parent/'data'/'debug'


def log_event(event, **details):
    now = datetime.now(timezone.utc)
    path = DEBUG/now.strftime('%Y-%m-%d')/(now.strftime('%H%M%S_')+uuid4().hex+'.json')
    write_json(path, {'event': event, 'time_utc': now.isoformat(), **details})
    if event in {'chat_completed','document_search'}:
        from material_capture import capture
        capture('answer' if event=='chat_completed' else 'retrieval',
                {key:value for key,value in details.items() if key!='request'})
    elif details.get('status')=='failed':
        from material_capture import capture
        capture('error',{'event':event,**{key:value for key,value in details.items() if key!='traceback'}})
    return path


def log_error(event, error, **context):
    return log_event(event, status='failed', error_type=type(error).__name__, error=str(error),
                     traceback=''.join(traceback.format_exception(error)), context=context)
