"""The Build With Abdallah beginner series in publication order.

The curriculum progression takes inspiration from https://shiplikeanengineer.com/.
"""
import json


LESSONS = (
    ('Define the app before you prompt the coding agent',
     'turn a vague checkout idea into a one-page brief for one desk worker, one loan workflow, '
     'a concrete scope cut, and three observable acceptance checks'),
    ('Give your coding agent the context it needs',
     'write an agent prompt for the checkout form, with the files to inspect, boundaries, '
     'one acceptance check, and a request to describe the plan before editing'),
    ('Describe the screen and its states',
     'make a state table for one checkout screen, including what the desk worker sees '
     'and can do while loading, with an empty list, after a successful loan, and after an error'),
    ('Map what happens after the user clicks',
     'trace a checkout request through input validation, recording the loan, and updating '
     'the availability display, then trace what happens when the equipment is already on loan'),
    ('Use Git to review one change at a time',
     'inspect a small diff for a checkout form change, spot an unrelated edit, and record '
     'which acceptance check supports committing the intended change'),
    ('Test the result before you call it done',
     'define the inputs and expected results for checking out an available item and for '
     'trying to check out that same item again before it is returned'),
    ('Debug one assumption at a time',
     'reproduce a stale availability display, narrow down whether the saved loan or displayed '
     'list is wrong, and use that observation to guide the next agent request'),
    ('Ship your first app and check it in production',
     'write a release checklist with a test checkout, a rollback trigger, and a way to verify '
     'the deployed app using sample equipment and a desk worker’s test account'),
)


def next_lesson(state_directory):
    completed = set()
    for path in state_directory.glob('*.json'):
        record = json.loads(path.read_text())
        if record.get('status') == 'DISTRIBUTED' and record.get('owner_notified') is True:
            completed.add(record.get('series_chapter'))

    for number, (title, exercise) in enumerate(LESSONS, 1):
        if number not in completed:
            return number, f'Ship Your First AI-Built App, Part {number}: {title}', exercise
    return None
