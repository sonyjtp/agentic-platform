package com.company.mcpserver.client

import io.micronaut.context.annotation.Value
import io.micronaut.http.HttpHeaders
import io.micronaut.http.MediaType
import io.micronaut.http.annotation.Get
import io.micronaut.http.annotation.Header
import io.micronaut.http.annotation.PathVariable
import io.micronaut.http.client.annotation.Client
import reactor.core.publisher.Mono

/**
 * Declarative HTTP client for the external API.
 *
 * The base URL is injected from application.yml (→ env var EXTERNAL_API_BASE_URL).
 *
 * IMPORTANT: Micronaut's OTel tracing instrumentation automatically injects the
 * W3C traceparent header into every outgoing call here, extending the distributed
 * trace from the Agent Brain all the way into the external API call.
 *
 * Add more methods here as your external API surface grows.
 */
@Client("\${external.api.base-url}")
interface ExternalApiClient {

    /**
     * Example: fetch a resource by ID from the external API.
     * Replace this with your actual API endpoints.
     */
    @Get("/resources/{id}", produces = [MediaType.APPLICATION_JSON])
    fun getResource(
        @PathVariable id: String,
        @Header("X-Api-Key") apiKey: String,
    ): Mono<Map<String, Any>>
}
