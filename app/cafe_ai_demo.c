
#include <stdio.h>
#include <string.h>

#include "cafe_ai_bridge.h"

int main(void)
{
    char message[512];
    char reply[CAFE_AI_REPLY_SIZE];

    printf("\n");
    printf("====================================\n");
    printf("       BEAN & BLOOM AI CLIENT       \n");
    printf("====================================\n");

    printf("Connected service: Python FastAPI\n");
    printf("AI model: Qwen3 8B\n");

    printf("\nType 'exit' to quit.\n");

    while (1)
    {
        printf("\nYou: ");

        if (!fgets(message, sizeof(message), stdin))
            break;

        message[strcspn(message, "\r\n")] = '\0';

        if (strcmp(message, "exit") == 0 ||
            strcmp(message, "quit") == 0)
            break;

        if (message[0] == '\0')
            continue;

        printf("Bean & Bloom AI: Thinking...\n");

        if (cafe_ai_chat(
                message,
                reply,
                sizeof(reply)))
        {
            printf("\nBean & Bloom AI: %s\n", reply);
        }
        else
        {
            printf("\nConnection error: %s\n", reply);
        }
    }

    printf("\nAI client closed.\n");

    return 0;
}
