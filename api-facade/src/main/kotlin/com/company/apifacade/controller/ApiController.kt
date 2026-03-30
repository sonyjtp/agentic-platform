package com.company.apifacade.controller

import com.company.apifacade.service.AgentProxyService
import io.micronaut.http.HttpResponse
import io.micronaut.http.MediaType
import io.micronaut.http.annotation.Body
import io.micronaut.http.annotation.Controller
import io.micronaut.http.annotation.Post
import io.micronaut.security.annotation.Secured
import io.micronaut.security.authentication.Authentication
import io.micronaut.security.rules.SecurityRule
import io.micronaut.validation.Validated
import jakarta.validation.Valid
import jakarta.validation.constraints.NotBlank
import org.slf4j.LoggerFactory
import reactor.core.publisher.Mono
import java.util.UUID

/**
 * Public-facing API controller.
 *
 * All routes require a valid JWT (enforced by @Secured).
 * The JWT subject is extracted from the Authentication object and
 * forwarded as the sessionId for end-to-end traceability.
 */
@Controller("/api/v1")
@Secured(SecurityRule.IS_AUTHENTICATED)
@Validated
class ApiController(private val agentProxyService: AgentProxyService) {

    private val log = LoggerFactory.getLogger(ApiController::class.java)

    @Post("/prompt", consumes = [MediaType.APPLICATION_JSON], produces = [MediaType.APPLICATION_JSON])
    fun prompt(
        @Body @Valid request: PromptRequest,
        authentication: Authentication,
    ): Mono<HttpResponse<PromptResponse>> {
        val sessionId = authentication.name ?: UUID.randomUUID().toString()
        log.info("Received prompt request [subject={}, sessionId={}]", authentication.name, sessionId)

        return agentProxyService
            .invoke(prompt = request.prompt, sessionId = sessionId)
            .map { agentResponse ->
                HttpResponse.ok(
                    PromptResponse(
                        answer = agentResponse.answer,
                        sessionId = agentResponse.sessionId,
                    )
                )
            }
    }
}

data class PromptRequest(
    @field:NotBlank val prompt: String,
)

data class PromptResponse(
    val answer: String,
    val sessionId: String,
)
