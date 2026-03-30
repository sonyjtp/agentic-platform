package com.company.apifacade.service

import io.micronaut.context.annotation.Value
import io.micronaut.http.HttpHeaders
import io.micronaut.http.HttpRequest
import io.micronaut.http.MediaType
import io.micronaut.http.annotation.Body
import io.micronaut.http.annotation.Header
import io.micronaut.http.annotation.Post
import io.micronaut.http.client.annotation.Client
import jakarta.inject.Singleton
import org.slf4j.LoggerFactory
import reactor.core.publisher.Mono

/**
 * Declarative HTTP client that calls the Agent Brain's /invoke endpoint.
 *
 * Micronaut's HTTP client automatically propagates the W3C traceparent header
 * when OpenTelemetry tracing is enabled — no manual header injection needed.
 */
@Client("\${agent.brain.url}")
interface AgentBrainClient {
    @Post("/invoke", consumes = [MediaType.APPLICATION_JSON], produces = [MediaType.APPLICATION_JSON])
    fun invoke(
        @Body request: AgentInvokeRequest,
        @Header("X-Internal-Secret") internalSecret: String,
    ): Mono<AgentInvokeResponse>
}

data class AgentInvokeRequest(
    val prompt: String,
    val sessionId: String,
)

data class AgentInvokeResponse(
    val answer: String,
    val sessionId: String,
)

/**
 * Service that wraps [AgentBrainClient] and adds logging, error mapping,
 * and any pre/post-processing before handing the result back to the controller.
 */
@Singleton
class AgentProxyService(
    private val agentBrainClient: AgentBrainClient,
    @Value("\${agent.brain.internal-secret}") private val internalSecret: String,
) {
    private val log = LoggerFactory.getLogger(AgentProxyService::class.java)

    fun invoke(prompt: String, sessionId: String): Mono<AgentInvokeResponse> {
        log.info("Forwarding prompt to Agent Brain [sessionId={}]", sessionId)
        return agentBrainClient
            .invoke(AgentInvokeRequest(prompt = prompt, sessionId = sessionId), internalSecret)
            .doOnSuccess { log.info("Agent Brain responded [sessionId={}]", sessionId) }
            .doOnError { e -> log.error("Agent Brain error [sessionId={}]", sessionId, e) }
    }
}
