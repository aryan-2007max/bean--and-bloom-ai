@'
#include "cafe_ai_bridge.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

#define MAX_RESPONSE_SIZE 65536
#define API_URL "http://127.0.0.1:8000/chat?message="

static char *url_encode(const char *input)
{
    static const char hex[] = "0123456789ABCDEF";

    size_t length = strlen(input);
    char *output = malloc(length * 3 + 1);
    size_t i, j = 0;

    if (!output)
        return NULL;

    for (i = 0; i < length; i++)
    {
        unsigned char c = (unsigned char)input[i];

        if ((c >= 'a' && c <= 'z') ||
            (c >= 'A' && c <= 'Z') ||
            (c >= '0' && c <= '9') ||
            c == '-' || c == '_' || c == '.' || c == '~')
        {
            output[j++] = (char)c;
        }
        else
        {
            output[j++] = '%';
            output[j++] = hex[c >> 4];
            output[j++] = hex[c & 15];
        }
    }

    output[j] = '\0';
    return output;
}

static int extract_ai_response(
    const char *json,
    char *output,
    size_t capacity
)
{
    const char *cursor;
    size_t length = 0;

    if (!json || !output || capacity == 0)
        return 0;

    cursor = strstr(json, "\"ai_response\"");
    if (!cursor)
        return 0;

    cursor = strchr(cursor, ':');
    if (!cursor)
        return 0;

    cursor++;

    while (*cursor && isspace((unsigned char)*cursor))
        cursor++;

    if (*cursor != '"')
        return 0;

    cursor++;

    while (*cursor && *cursor != '"')
    {
        char c = *cursor++;

        if (c == '\\')
        {
            if (!*cursor)
                return 0;

            c = *cursor++;

            switch (c)
            {
                case '"':  c = '"';  break;
                case '\\': c = '\\'; break;
                case '/':  c = '/';  break;
                case 'n':  c = '\n'; break;
                case 'r':  c = '\r'; break;
                case 't':  c = '\t'; break;
                default: return 0;
            }
        }

        if (length + 1 >= capacity)
            return 0;

        output[length++] = c;
    }

    if (*cursor != '"')
        return 0;

    output[length] = '\0';
    return 1;
}

int cafe_ai_chat(
    const char *message,
    char *reply,
    size_t reply_capacity
)
{
    char *encoded_message = NULL;
    char *command = NULL;
    char *response_body = NULL;

    FILE *pipe = NULL;
    size_t command_length;
    size_t response_length = 0;
    size_t bytes_read;
    int exit_code;
    int success = 0;

    if (!message || !reply || reply_capacity == 0)
        return 0;

    reply[0] = '\0';

    encoded_message = url_encode(message);
    if (!encoded_message)
        goto cleanup;

    command_length =
        strlen(API_URL) +
        strlen(encoded_message) +
        128;

    command = malloc(command_length);
    if (!command)
        goto cleanup;

    snprintf(
        command,
        command_length,
        "curl.exe -sS --fail -X POST \"" API_URL "%s\"",
        encoded_message
    );

    response_body = malloc(MAX_RESPONSE_SIZE + 1);
    if (!response_body)
        goto cleanup;

    pipe = _popen(command, "rb");
    if (!pipe)
        goto cleanup;

    while ((bytes_read = fread(
                response_body + response_length,
                1,
                MAX_RESPONSE_SIZE - response_length,
                pipe)) > 0)
    {
        response_length += bytes_read;

        if (response_length >= MAX_RESPONSE_SIZE)
            break;
    }

    exit_code = _pclose(pipe);
    pipe = NULL;

    response_body[response_length] = '\0';

    if (exit_code != 0)
        goto cleanup;

    success = extract_ai_response(
        response_body,
        reply,
        reply_capacity
    );

cleanup:

    if (pipe)
        _pclose(pipe);

    if (!success && reply_capacity > 0)
    {
        snprintf(
            reply,
            reply_capacity,
            "Unable to contact the Bean & Bloom AI service."
        );
    }

    free(encoded_message);
    free(command);
    free(response_body);

    return success;
}
'@ | Set-Content -Encoding ASCII .\cafe_ai_bridge.c