
#ifndef CAFE_AI_BRIDGE_H
#define CAFE_AI_BRIDGE_H

#include <stddef.h>

#define CAFE_AI_REPLY_SIZE 8192

int cafe_ai_chat(
    const char *message,
    char *reply,
    size_t reply_capacity
);

#endif
