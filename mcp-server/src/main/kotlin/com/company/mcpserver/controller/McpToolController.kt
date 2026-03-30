package com.company.mcpserver.controller

import com.company.mcpserver.service.McpToolService
import io.micronaut.http.MediaType
import io.micronaut.http.annotation.Body
import io.micronaut.http.annotation.Controller
import io.micronaut.http.annotation.Post
import io.micronaut.validation.Validated
import jakarta.validation.Valid
import jakarta.validation.constraints.NotBlank
import org.slf4j.LoggerFactory
import reactor.core.publisher.Mono

/**
 * MCP Tool Controller — receives tool invocation requests from the Agent Brain.
 *
 * This controller is NOT exposed to the public internet. It is only reachable
 * from the Agent Brain via private network / VPC peering.
 *
 * The W3C traceparent header from the Agent Brain is automatically extracted by
 * Micronaut's OTel instrumentation, placing all calls in the same Grafana trace.
 */
@Controller("/mcp/tool")
@Validated
class McpToolController(private val mcpToolService: McpToolService) {

    private val log = LoggerFactory.getLogger(McpToolController::class.java)

    @Post("/invoke", consumes = [MediaType.APPLICATION_JSON], produces = [MediaType.APPLICATION_JSON])
    fun invoke(@Body @Valid request: ToolInvokeRequest): Mono<ToolInvokeResponse> {
        log.info("MCP tool invocation [tool={}]", request.toolName)
        return mcpToolService
            .invoke(toolName = request.toolName, parameters = request.parameters)
            .map { result -> ToolInvokeResponse(toolName = request.toolName, result = result) }
    }
}

data class ToolInvokeRequest(
    @field:NotBlank val toolName: String,
    val parameters: Map<String, Any> = emptyMap(),
)

data class ToolInvokeResponse(
    val toolName: String,
    val result: Map<String, Any>,
)
