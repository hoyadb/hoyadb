#!/usr/bin/env python3
"""Probe authentication using a protected, nonexistent deployment lookup; never upload.

A denial without credentials followed by not-found with credentials is evidence
that the protected API accepted the token. It is not proof of namespace publishing
permissions; only validation of the real candidate can establish those.
"""
import base64
import binascii
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

URL = 'https://central.sonatype.com/api/v1/publisher/status?id=00000000-0000-0000-0000-000000000000'


def status(token=None):
    headers = {'Authorization': 'Bearer ' + token} if token else {}
    request = Request(URL, data=b'', headers=headers, method='POST')
    try:
        with urlopen(request, timeout=30) as response: return response.status
    except HTTPError as error:
        error.close()
        return error.code


def check(token):
    try:
        user, password = base64.b64decode(token, validate=True).split(b':', 1)
        if not user or not password: raise ValueError()
    except (ValueError, binascii.Error):
        raise ValueError('Central token format must be base64(username:password), without whitespace') from None
    anonymous, authenticated = status(), status(token)
    if anonymous not in [401, 403] or authenticated != 404:
        raise ValueError(f'Central authentication probe failed (anonymous={anonymous}, authenticated={authenticated}); no upload attempted')
    return {'authentication': 'accepted-by-protected-lookup', 'namespace_permissions': 'unverified'}


if __name__ == '__main__': print(json.dumps(check(os.environ.get('CENTRAL_TOKEN', ''))))
