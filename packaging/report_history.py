"""Preserve sanitized failed reports before acknowledging their delivery."""
import hashlib

PAGE_SIZE = 10


def archive_failure(issue, report_body, call, enabled, check_destination):
    number = issue.get('number')
    count = issue.get('comments', 0)
    if type(number) is not int or number <= 0 or type(count) is not int or count < 0:
        return 'invalid_issue'
    if not enabled():
        return 'disabled'
    # The caller supplies only the already-normalized report body, never old issue text.
    if not isinstance(report_body, str) or not report_body or len(report_body) > 16384:
        return 'report_error'
    marker = hashlib.sha256(report_body.encode('utf-8')).hexdigest()
    payload = {'body': 'NikioCam failure history | ' + marker + '\n\n' + report_body}
    endpoint = '/issues/' + str(number) + '/comments'
    last = max(1, (count + PAGE_SIZE - 1) // PAGE_SIZE)
    # Bound reads to two recent pages. A retry normally finds its own comment.
    for page in range(max(1, last - 1), last + 1):
        comments = call('GET', endpoint + '?per_page=' + str(PAGE_SIZE) + '&page=' + str(page), None)
        if not isinstance(comments, list) or len(comments) > PAGE_SIZE:
            return 'report_error'
        if any(isinstance(c, dict) and c.get('body') == payload['body'] for c in comments):
            return 'sent'
    if not enabled():
        return 'disabled'
    status = check_destination(call('GET', '', None))
    if status != 'ready':
        return status
    if not enabled():
        return 'disabled'
    call('POST', endpoint, payload)
    return 'sent'
