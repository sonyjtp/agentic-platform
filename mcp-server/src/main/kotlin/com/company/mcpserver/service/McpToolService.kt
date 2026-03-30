package com.company.mcpserver.service

import com.company.mcpserver.client.ExternalApiClient
import io.micronaut.context.annotation.Value
import jakarta.inject.Singleton
import org.slf4j.LoggerFactory
import reactor.core.publisher.Mono

/**
 * Routes tool invocations to the appropriate external API call.
 *
 * Add new tools by adding entries to the [invoke] when-expression and
 * new methods on [ExternalApiClient].
 */
@Singleton
class McpToolService(
    private val externalApiClient: ExternalApiClient,
    @Value("\${external.api.api-key}") private val apiKey: String,
) {
    private val log = LoggerFactory.getLogger(McpToolService::class.java)

    fun invoke(toolName: String, parameters: Map<String, Any>): Mono<Map<String, Any>> {
        log.info("Dispatching tool [tool={}, params={}]", toolName, parameters.keys)
        return when (toolName) {
            "get_resource" -> {
                val id = parameters["id"]?.toString()
                    ?: return Mono.error(IllegalArgumentException("Missing parameter: id"))
                externalApiClient.getResource(id = id, apiKey = apiKey)
            }
            // TODO: Add additional tool mappings here as your external API grows
            else -> Mono.error(IllegalArgumentException("Unknown tool: $toolName"))
        }
    }
}
