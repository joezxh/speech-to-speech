--
-- PostgreSQL database dump
--

\restrict nI43hHUd7wVW7v7jdwUaMFvZdH5Av4BvsJSq5MylH6aDqT1KEA9YYeXGVSQvzhk

-- Dumped from database version 17.11 (Debian 17.11-1.pgdg12+2)
-- Dumped by pg_dump version 17.11 (Debian 17.11-1.pgdg12+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: tool_calendar_event; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.tool_calendar_event (
    id integer NOT NULL,
    owner character varying(64) DEFAULT ''::character varying NOT NULL,
    title character varying(256) NOT NULL,
    start_at character varying(32) DEFAULT ''::character varying NOT NULL,
    end_at character varying(32) DEFAULT ''::character varying NOT NULL,
    description character varying(1024) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL
);


ALTER TABLE public.tool_calendar_event OWNER TO "ai-user";

--
-- Name: TABLE tool_calendar_event; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_calendar_event.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_calendar_event.owner; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_calendar_event.title; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_calendar_event.start_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_calendar_event.end_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_calendar_event.description; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_calendar_event.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ai_console_calendar_event_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.ai_console_calendar_event_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.ai_console_calendar_event_id_seq OWNER TO "ai-user";

--
-- Name: ai_console_calendar_event_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.ai_console_calendar_event_id_seq OWNED BY public.tool_calendar_event.id;


--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


ALTER TABLE public.alembic_version OWNER TO "ai-user";

--
-- Name: bas_cluster; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.bas_cluster (
    id integer NOT NULL,
    name character varying(64) NOT NULL,
    registry character varying(255) DEFAULT ''::character varying NOT NULL,
    policy character varying(16) DEFAULT 'least'::character varying NOT NULL,
    note character varying(255) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    baseline_profile character varying(64) DEFAULT 'prod'::character varying NOT NULL
);


ALTER TABLE public.bas_cluster OWNER TO "ai-user";

--
-- Name: TABLE bas_cluster; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_cluster.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_cluster.name; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_cluster.registry; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_cluster.policy; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_cluster.note; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_cluster.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_cluster.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_cluster.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_cluster.baseline_profile; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: bas_instance; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.bas_instance (
    id integer NOT NULL,
    instance_id character varying(64) NOT NULL,
    base_url character varying(255) NOT NULL,
    weight integer DEFAULT 1 NOT NULL,
    max_sessions_hint integer,
    labels_json json NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    drain_requested boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    cluster_id character varying(64) DEFAULT 'default'::character varying NOT NULL,
    machine_id character varying(64)
);


ALTER TABLE public.bas_instance OWNER TO "ai-user";

--
-- Name: TABLE bas_instance; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.instance_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.base_url; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.weight; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.max_sessions_hint; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.labels_json; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.enabled; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.drain_requested; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.cluster_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_instance.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: bas_machine; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.bas_machine (
    id integer NOT NULL,
    machine_id character varying(64) NOT NULL,
    cluster_id character varying(64) DEFAULT ''::character varying NOT NULL,
    profile character varying(64),
    addr character varying(255) DEFAULT ''::character varying NOT NULL,
    role character varying(16) DEFAULT 'agent'::character varying NOT NULL,
    gpu character varying(64) DEFAULT ''::character varying NOT NULL,
    gpu_total_gb double precision,
    version character varying(64) DEFAULT ''::character varying NOT NULL,
    state character varying(16) DEFAULT 'pending_register'::character varying NOT NULL,
    registry_mode character varying(16) DEFAULT 'manual'::character varying NOT NULL,
    agent_version character varying(64) DEFAULT ''::character varying NOT NULL,
    protocol_version integer DEFAULT 1 NOT NULL,
    agent_caps json DEFAULT '[]'::json NOT NULL,
    token_hash character varying(64),
    register_code_hash character varying(64),
    last_seen_at timestamp with time zone,
    created_by character varying(64) DEFAULT ''::character varying NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    gpu_util_pct integer,
    cpu_pct double precision,
    load_avg json DEFAULT '[]'::json NOT NULL,
    mem_total_gb double precision,
    mem_used_gb double precision,
    mem_pct double precision,
    gpu_mem_used_gb double precision,
    gpu_mem_total_gb double precision,
    pipeline_vram_gb double precision,
    collected_at character varying(40) DEFAULT ''::character varying NOT NULL,
    deployment_json json DEFAULT '{}'::json NOT NULL,
    platform character varying(16) DEFAULT 'gpu'::character varying NOT NULL,
    driver character varying(64) DEFAULT ''::character varying NOT NULL
);


ALTER TABLE public.bas_machine OWNER TO "ai-user";

--
-- Name: TABLE bas_machine; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.cluster_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.profile; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.addr; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.role; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.gpu; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.gpu_total_gb; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.version; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.state; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.registry_mode; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.agent_version; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.protocol_version; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.agent_caps; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.token_hash; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.register_code_hash; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.last_seen_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.created_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.gpu_util_pct; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.cpu_pct; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.load_avg; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.mem_total_gb; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.mem_used_gb; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.mem_pct; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.gpu_mem_used_gb; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.gpu_mem_total_gb; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.pipeline_vram_gb; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.collected_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.deployment_json; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.platform; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_machine.driver; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: bas_user; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.bas_user (
    id integer NOT NULL,
    username character varying(64) NOT NULL,
    password_hash character varying(255) NOT NULL,
    role character varying(16) DEFAULT 'operator'::character varying NOT NULL,
    disabled boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone NOT NULL,
    last_login_at timestamp with time zone
);


ALTER TABLE public.bas_user OWNER TO "ai-user";

--
-- Name: TABLE bas_user; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_user.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_user.username; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_user.password_hash; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_user.role; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_user.disabled; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_user.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_user.last_login_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: bas_voice; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.bas_voice (
    id character varying(26) NOT NULL,
    name character varying(64) NOT NULL,
    source character varying(16) NOT NULL,
    backend character varying(16) NOT NULL,
    language character varying(16),
    status character varying(16) DEFAULT 'draft'::character varying NOT NULL,
    audio_relpath character varying(255),
    audio_bytes integer DEFAULT 0 NOT NULL,
    audio_seconds double precision DEFAULT '0'::double precision NOT NULL,
    trim_start_ms integer DEFAULT 0 NOT NULL,
    trim_end_ms integer,
    ref_text text,
    instruct text,
    spk_relpath character varying(255),
    rvq_relpath character varying(255),
    error_code character varying(32),
    created_at timestamp with time zone NOT NULL,
    created_by character varying(64) NOT NULL,
    consent_ack_at timestamp with time zone NOT NULL,
    retention_days integer DEFAULT 30 NOT NULL,
    model_id character varying(128)
);


ALTER TABLE public.bas_voice OWNER TO "ai-user";

--
-- Name: TABLE bas_voice; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.name; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.source; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.backend; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.language; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.audio_relpath; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.audio_bytes; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.audio_seconds; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.trim_start_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.trim_end_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.ref_text; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.instruct; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.spk_relpath; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.rvq_relpath; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.error_code; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.created_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.consent_ack_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN bas_voice.retention_days; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: cb_delivery_log; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.cb_delivery_log (
    id integer NOT NULL,
    target_id integer,
    event_type character varying(32) NOT NULL,
    triggered_at timestamp with time zone NOT NULL,
    request_url character varying(1024) NOT NULL,
    request_payload text DEFAULT ''::text NOT NULL,
    attempt integer DEFAULT 1 NOT NULL,
    http_status integer,
    response_snippet text DEFAULT ''::text NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL,
    status character varying(16) NOT NULL,
    error character varying(1024) DEFAULT ''::character varying NOT NULL
);


ALTER TABLE public.cb_delivery_log OWNER TO "ai-user";

--
-- Name: TABLE cb_delivery_log; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.target_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.event_type; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.triggered_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.request_url; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.request_payload; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.attempt; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.http_status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.response_snippet; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.duration_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_delivery_log.error; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: callback_delivery_log_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.callback_delivery_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.callback_delivery_log_id_seq OWNER TO "ai-user";

--
-- Name: callback_delivery_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.callback_delivery_log_id_seq OWNED BY public.cb_delivery_log.id;


--
-- Name: cb_target; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.cb_target (
    id integer NOT NULL,
    name character varying(128) NOT NULL,
    target_type character varying(16) NOT NULL,
    base_url character varying(512) NOT NULL,
    auth_type character varying(16) DEFAULT 'none'::character varying NOT NULL,
    auth_header_name character varying(128),
    auth_token character varying(512) DEFAULT ''::character varying NOT NULL,
    extra_headers json DEFAULT '{}'::json NOT NULL,
    timeout_ms integer DEFAULT 3000 NOT NULL,
    retry_max_attempts integer DEFAULT 3 NOT NULL,
    retry_backoff_ms integer DEFAULT 500 NOT NULL,
    events json DEFAULT '[]'::json NOT NULL,
    filters json,
    enabled boolean DEFAULT true NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.cb_target OWNER TO "ai-user";

--
-- Name: TABLE cb_target; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.name; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.target_type; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.base_url; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.auth_type; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.auth_header_name; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.auth_token; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.extra_headers; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.timeout_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.retry_max_attempts; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.retry_backoff_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.events; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.filters; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.enabled; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cb_target.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: callback_target_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.callback_target_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.callback_target_id_seq OWNER TO "ai-user";

--
-- Name: callback_target_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.callback_target_id_seq OWNED BY public.cb_target.id;


--
-- Name: cfg_agent_config_version; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.cfg_agent_config_version (
    machine_id character varying(64) NOT NULL,
    config_version integer NOT NULL,
    yaml_hash character varying(80) DEFAULT ''::character varying NOT NULL,
    yaml_text text NOT NULL,
    rendered_at timestamp with time zone NOT NULL
);


ALTER TABLE public.cfg_agent_config_version OWNER TO "ai-user";

--
-- Name: TABLE cfg_agent_config_version; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_agent_config_version.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_agent_config_version.config_version; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_agent_config_version.yaml_hash; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_agent_config_version.yaml_text; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_agent_config_version.rendered_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: cfg_config; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.cfg_config (
    id integer NOT NULL,
    config_key character varying(128) NOT NULL,
    value character varying(1024) DEFAULT ''::character varying NOT NULL,
    description character varying(255) DEFAULT ''::character varying NOT NULL,
    restart_required boolean DEFAULT false NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.cfg_config OWNER TO "ai-user";

--
-- Name: TABLE cfg_config; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_config.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_config.config_key; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_config.value; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_config.description; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_config.restart_required; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_config.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_config.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_config.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: cfg_front_setting; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.cfg_front_setting (
    id integer NOT NULL,
    config_key character varying(128) NOT NULL,
    value character varying(2048) DEFAULT ''::character varying NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.cfg_front_setting OWNER TO "ai-user";

--
-- Name: TABLE cfg_front_setting; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_front_setting.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_front_setting.config_key; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_front_setting.value; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_front_setting.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_front_setting.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: cfg_machine_draft; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.cfg_machine_draft (
    id integer NOT NULL,
    machine_id character varying(64) NOT NULL,
    param_key character varying(128) NOT NULL,
    value character varying(1024) DEFAULT ''::character varying NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.cfg_machine_draft OWNER TO "ai-user";

--
-- Name: TABLE cfg_machine_draft; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_draft.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_draft.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_draft.param_key; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_draft.value; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_draft.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_draft.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: cfg_machine_value; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.cfg_machine_value (
    id integer NOT NULL,
    machine_id character varying(64) NOT NULL,
    param_key character varying(128) NOT NULL,
    actual_value character varying(1024) DEFAULT ''::character varying NOT NULL,
    observed_at timestamp with time zone NOT NULL
);


ALTER TABLE public.cfg_machine_value OWNER TO "ai-user";

--
-- Name: TABLE cfg_machine_value; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_value.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_value.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_value.param_key; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_value.actual_value; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_machine_value.observed_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: cfg_template; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.cfg_template (
    id integer NOT NULL,
    name character varying(128) NOT NULL,
    effect character varying(16) DEFAULT 'runtime'::character varying NOT NULL,
    platform character varying(16) DEFAULT 'gpu'::character varying NOT NULL,
    status character varying(16) DEFAULT 'draft'::character varying NOT NULL,
    scene character varying(32) DEFAULT ''::character varying NOT NULL,
    min_vram_gb double precision,
    fields_json json NOT NULL,
    description character varying(512) DEFAULT ''::character varying NOT NULL,
    created_by character varying(64) DEFAULT ''::character varying NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.cfg_template OWNER TO "ai-user";

--
-- Name: TABLE cfg_template; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.name; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.effect; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.platform; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.scene; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.min_vram_gb; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.fields_json; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.description; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.created_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN cfg_template.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: deploy_agent_sync_run; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.deploy_agent_sync_run (
    id integer NOT NULL,
    machine_id character varying(64) NOT NULL,
    status character varying(16) DEFAULT 'ok'::character varying NOT NULL,
    actor character varying(64) DEFAULT ''::character varying NOT NULL,
    summary json NOT NULL,
    associations json NOT NULL,
    missing json NOT NULL,
    degraded json NOT NULL,
    errors json NOT NULL,
    started_at timestamp with time zone NOT NULL,
    finished_at timestamp with time zone NOT NULL,
    created_at timestamp with time zone NOT NULL
);


ALTER TABLE public.deploy_agent_sync_run OWNER TO "ai-user";

--
-- Name: deploy_agent_sync_run_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.deploy_agent_sync_run_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.deploy_agent_sync_run_id_seq OWNER TO "ai-user";

--
-- Name: deploy_agent_sync_run_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.deploy_agent_sync_run_id_seq OWNED BY public.deploy_agent_sync_run.id;


--
-- Name: mdl_backend; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.mdl_backend (
    id integer NOT NULL,
    backend_name character varying(128) NOT NULL,
    kind character varying(16) DEFAULT ''::character varying NOT NULL,
    config_prefix character varying(64) DEFAULT ''::character varying NOT NULL,
    vram_mb integer,
    capabilities json NOT NULL,
    required_extra character varying(64),
    param_schema json NOT NULL,
    source character varying(32) DEFAULT 'builtin_seed'::character varying NOT NULL,
    synced_at timestamp with time zone
);


ALTER TABLE public.mdl_backend OWNER TO "ai-user";

--
-- Name: TABLE mdl_backend; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_backend.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_backend.backend_name; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_backend.kind; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_backend.config_prefix; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_backend.vram_mb; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_backend.capabilities; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_backend.required_extra; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_backend.param_schema; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_backend.source; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_backend.synced_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: mdl_card; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.mdl_card (
    id integer NOT NULL,
    model_id character varying(128) NOT NULL,
    name character varying(128) DEFAULT ''::character varying NOT NULL,
    kind character varying(16) DEFAULT ''::character varying NOT NULL,
    version character varying(64) DEFAULT ''::character varying NOT NULL,
    provider character varying(128) DEFAULT ''::character varying NOT NULL,
    repo_id character varying(255),
    backend_name character varying(128) DEFAULT ''::character varying NOT NULL,
    weight_format character varying(32) DEFAULT ''::character varying NOT NULL,
    default_load_params json NOT NULL,
    min_vram_gb double precision,
    license character varying(64),
    status character varying(16) DEFAULT 'available'::character varying NOT NULL,
    notes character varying(2048) DEFAULT ''::character varying NOT NULL,
    managed_status character varying(16) DEFAULT 'enabled'::character varying NOT NULL,
    managed_notes character varying(512) DEFAULT ''::character varying NOT NULL,
    service_tags json NOT NULL,
    source character varying(32) DEFAULT 'builtin_seed'::character varying NOT NULL,
    synced_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    model_names character varying(2048) DEFAULT ''::character varying NOT NULL,
    deployment character varying(16) DEFAULT 'local'::character varying NOT NULL,
    kinds json DEFAULT '[]'::json NOT NULL,
    model_file_names character varying(512) DEFAULT ''::character varying NOT NULL
);


ALTER TABLE public.mdl_card OWNER TO "ai-user";

--
-- Name: TABLE mdl_card; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.model_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.name; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.kind; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.version; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.provider; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.repo_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.backend_name; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.weight_format; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.default_load_params; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.min_vram_gb; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.license; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.notes; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.managed_status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.managed_notes; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.service_tags; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.source; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.synced_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.model_names; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.deployment; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.kinds; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_card.model_file_names; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: mdl_deployment; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.mdl_deployment (
    id integer NOT NULL,
    machine_id character varying(64) NOT NULL,
    model_card_id character varying(128) NOT NULL,
    service_id character varying(128) NOT NULL,
    startup_params json NOT NULL,
    collected_at timestamp with time zone,
    agent_state character varying(16) DEFAULT 'unregistered'::character varying NOT NULL,
    verified_at timestamp with time zone
);


ALTER TABLE public.mdl_deployment OWNER TO "ai-user";

--
-- Name: TABLE mdl_deployment; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_deployment.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_deployment.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_deployment.model_card_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_deployment.service_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_deployment.startup_params; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_deployment.collected_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_deployment.agent_state; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_deployment.verified_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: mdl_service; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.mdl_service (
    id integer NOT NULL,
    service_id character varying(128) NOT NULL,
    machine_id character varying(64) DEFAULT ''::character varying NOT NULL,
    kind character varying(32) DEFAULT 'pipeline'::character varying NOT NULL,
    engine character varying(64) DEFAULT ''::character varying NOT NULL,
    port integer,
    endpoint character varying(255) DEFAULT ''::character varying NOT NULL,
    state character varying(16) DEFAULT 'registered'::character varying NOT NULL,
    reg_info json NOT NULL,
    model_card_id character varying(128),
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.mdl_service OWNER TO "ai-user";

--
-- Name: TABLE mdl_service; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.service_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.kind; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.engine; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.port; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.endpoint; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.state; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.reg_info; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.model_card_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN mdl_service.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: model_backend_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.model_backend_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.model_backend_id_seq OWNER TO "ai-user";

--
-- Name: model_backend_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.model_backend_id_seq OWNED BY public.mdl_backend.id;


--
-- Name: model_card_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.model_card_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.model_card_id_seq OWNER TO "ai-user";

--
-- Name: model_card_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.model_card_id_seq OWNED BY public.mdl_card.id;


--
-- Name: model_deployment_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.model_deployment_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.model_deployment_id_seq OWNER TO "ai-user";

--
-- Name: model_deployment_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.model_deployment_id_seq OWNED BY public.mdl_deployment.id;


--
-- Name: ops_allocator_lease; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_allocator_lease (
    lease_key character varying(128) NOT NULL,
    instance_id character varying(64) NOT NULL,
    state character varying(16) DEFAULT 'pending'::character varying NOT NULL,
    expires_at timestamp with time zone,
    console_id character varying(64) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.ops_allocator_lease OWNER TO "ai-user";

--
-- Name: TABLE ops_allocator_lease; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_allocator_lease.lease_key; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_allocator_lease.instance_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_allocator_lease.state; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_allocator_lease.expires_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_allocator_lease.console_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_allocator_lease.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_allocator_lease.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_audit; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_audit (
    id integer NOT NULL,
    at timestamp with time zone NOT NULL,
    actor character varying(64) DEFAULT ''::character varying NOT NULL,
    role character varying(16) DEFAULT ''::character varying NOT NULL,
    action character varying(32) NOT NULL,
    profile character varying(64) DEFAULT ''::character varying NOT NULL,
    fields json NOT NULL,
    result character varying(8) DEFAULT 'ok'::character varying NOT NULL,
    error_code character varying(48),
    duration_s double precision,
    request_id character varying(64) DEFAULT ''::character varying NOT NULL
);


ALTER TABLE public.ops_audit OWNER TO "ai-user";

--
-- Name: TABLE ops_audit; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.actor; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.role; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.action; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.profile; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.fields; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.result; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.error_code; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.duration_s; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_audit.request_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_backend_metric; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_backend_metric (
    id integer NOT NULL,
    machine_id character varying(64) NOT NULL,
    kind character varying(16) NOT NULL,
    engine character varying(64) DEFAULT ''::character varying NOT NULL,
    model character varying(128) DEFAULT ''::character varying NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    calls integer DEFAULT 0 NOT NULL,
    errors integer DEFAULT 0 NOT NULL,
    latency_ms_sum integer DEFAULT 0 NOT NULL,
    window_s integer DEFAULT 0 NOT NULL,
    reported_by character varying(64) DEFAULT 'agent'::character varying NOT NULL
);


ALTER TABLE public.ops_backend_metric OWNER TO "ai-user";

--
-- Name: TABLE ops_backend_metric; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.kind; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.engine; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.model; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.observed_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.calls; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.errors; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.latency_ms_sum; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.window_s; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_backend_metric.reported_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_instance_metric; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_instance_metric (
    id integer NOT NULL,
    instance_id character varying(64) NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    observed_by character varying(64) NOT NULL,
    kind character varying(16) DEFAULT 'sample'::character varying NOT NULL,
    size integer,
    in_use integer,
    free integer,
    stuck integer,
    status character varying(16) NOT NULL,
    probe_ms integer,
    alloc_ok integer DEFAULT 0 NOT NULL,
    alloc_fail_no_instance integer DEFAULT 0 NOT NULL,
    alloc_fail_instance_503 integer DEFAULT 0 NOT NULL,
    evict_count integer DEFAULT 0 NOT NULL,
    recover_count integer DEFAULT 0 NOT NULL
);


ALTER TABLE public.ops_instance_metric OWNER TO "ai-user";

--
-- Name: TABLE ops_instance_metric; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.instance_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.observed_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.observed_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.kind; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.size; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.in_use; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.free; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.stuck; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.probe_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.alloc_ok; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.alloc_fail_no_instance; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.alloc_fail_instance_503; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.evict_count; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_metric.recover_count; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_instance_runtime; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_instance_runtime (
    id integer NOT NULL,
    instance_id character varying(64) NOT NULL,
    status character varying(16) DEFAULT 'unknown'::character varying NOT NULL,
    pool_size integer,
    in_use integer,
    stuck integer,
    probe_ms integer,
    capabilities json DEFAULT '[]'::json NOT NULL,
    capability_issues json DEFAULT '{}'::json NOT NULL,
    consecutive_failures integer DEFAULT 0 NOT NULL,
    consecutive_successes integer DEFAULT 0 NOT NULL,
    last_error character varying(255) DEFAULT ''::character varying NOT NULL,
    probe_history json DEFAULT '[]'::json NOT NULL,
    reserved integer DEFAULT 0 NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    observed_by character varying(64) DEFAULT ''::character varying NOT NULL
);


ALTER TABLE public.ops_instance_runtime OWNER TO "ai-user";

--
-- Name: TABLE ops_instance_runtime; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.instance_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.pool_size; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.in_use; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.stuck; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.probe_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.capabilities; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.capability_issues; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.consecutive_failures; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.consecutive_successes; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.last_error; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.probe_history; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.reserved; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.observed_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_instance_runtime.observed_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_lb_affinity; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_lb_affinity (
    affinity_key character varying(128) NOT NULL,
    machine_id character varying(64),
    instance_id character varying(64),
    rule_id integer,
    created_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone
);


ALTER TABLE public.ops_lb_affinity OWNER TO "ai-user";

--
-- Name: TABLE ops_lb_affinity; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_affinity.affinity_key; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_affinity.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_affinity.instance_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_affinity.rule_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_affinity.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_affinity.expires_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_lb_route_log; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_lb_route_log (
    id integer NOT NULL,
    at timestamp with time zone NOT NULL,
    session_key character varying(128) DEFAULT ''::character varying NOT NULL,
    rule_id integer,
    matched boolean DEFAULT false NOT NULL,
    instance_id character varying(64),
    sticky_hit boolean DEFAULT false NOT NULL,
    is_canary boolean DEFAULT false NOT NULL,
    input_tokens integer DEFAULT 0 NOT NULL,
    output_tokens integer DEFAULT 0 NOT NULL
);


ALTER TABLE public.ops_lb_route_log OWNER TO "ai-user";

--
-- Name: TABLE ops_lb_route_log; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_route_log.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_route_log.at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_route_log.session_key; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_route_log.rule_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_route_log.matched; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_route_log.instance_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_route_log.sticky_hit; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_route_log.is_canary; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_route_log.input_tokens; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_route_log.output_tokens; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_lb_rule; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_lb_rule (
    id integer NOT NULL,
    name character varying(64) NOT NULL,
    priority integer DEFAULT 100 NOT NULL,
    match_type character varying(16) DEFAULT 'default'::character varying NOT NULL,
    match_value character varying(255) DEFAULT ''::character varying NOT NULL,
    target_kind character varying(16) DEFAULT 'instance'::character varying NOT NULL,
    target_value character varying(255) DEFAULT ''::character varying NOT NULL,
    share_pct integer,
    sticky_ttl_s integer,
    enabled boolean DEFAULT true NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.ops_lb_rule OWNER TO "ai-user";

--
-- Name: TABLE ops_lb_rule; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.name; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.priority; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.match_type; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.match_value; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.target_kind; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.target_value; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.share_pct; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.sticky_ttl_s; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.enabled; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_lb_rule.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_machine_command; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_machine_command (
    id integer NOT NULL,
    command_id character varying(64) NOT NULL,
    machine_id character varying(64) NOT NULL,
    kind character varying(32) NOT NULL,
    payload json DEFAULT '{}'::json NOT NULL,
    status character varying(16) DEFAULT 'pending'::character varying NOT NULL,
    result json,
    error character varying(512) DEFAULT ''::character varying NOT NULL,
    expires_at timestamp with time zone,
    dispatched_at timestamp with time zone,
    finished_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.ops_machine_command OWNER TO "ai-user";

--
-- Name: TABLE ops_machine_command; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.command_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.kind; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.payload; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.result; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.error; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.expires_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.dispatched_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.finished_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_machine_command.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_proxy_metric; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_proxy_metric (
    id integer NOT NULL,
    instance_id character varying(64) NOT NULL,
    service character varying(32) NOT NULL,
    observed_at timestamp with time zone NOT NULL,
    observed_by character varying(64) DEFAULT ''::character varying NOT NULL,
    ok integer DEFAULT 0 NOT NULL,
    fail_count integer DEFAULT 0 NOT NULL,
    fail_reason character varying(64) DEFAULT ''::character varying NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL
);


ALTER TABLE public.ops_proxy_metric OWNER TO "ai-user";

--
-- Name: TABLE ops_proxy_metric; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_proxy_metric.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_proxy_metric.instance_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_proxy_metric.service; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_proxy_metric.observed_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_proxy_metric.observed_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_proxy_metric.ok; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_proxy_metric.fail_count; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_proxy_metric.fail_reason; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_proxy_metric.duration_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_token_metric; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_token_metric (
    id integer NOT NULL,
    machine_id character varying(64) NOT NULL,
    workload_id integer,
    observed_at timestamp with time zone NOT NULL,
    input_tokens integer DEFAULT 0 NOT NULL,
    output_tokens integer DEFAULT 0 NOT NULL,
    responses integer DEFAULT 0 NOT NULL,
    audio_duration_s double precision,
    window_s integer DEFAULT 0 NOT NULL,
    reported_by character varying(64) DEFAULT 'agent'::character varying NOT NULL
);


ALTER TABLE public.ops_token_metric OWNER TO "ai-user";

--
-- Name: TABLE ops_token_metric; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_token_metric.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_token_metric.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_token_metric.workload_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_token_metric.observed_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_token_metric.input_tokens; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_token_metric.output_tokens; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_token_metric.responses; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_token_metric.audio_duration_s; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_token_metric.window_s; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_token_metric.reported_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_turn_latency; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_turn_latency (
    response_key character varying(96) NOT NULL,
    turn_revision integer NOT NULL,
    turn_id character varying(96),
    source character varying(16) DEFAULT ''::character varying NOT NULL,
    status character varying(16) DEFAULT ''::character varying NOT NULL,
    smart_status character varying(16),
    e2e_ms integer,
    stt_ms integer,
    llm_ms integer,
    tts_ttfa_ms integer,
    vad_decision_ms integer,
    hold_ms integer,
    logged_at timestamp with time zone NOT NULL,
    raw_offset integer DEFAULT 0 NOT NULL,
    ingested_at timestamp with time zone NOT NULL,
    machine_id character varying(64),
    instance_id character varying(64),
    audio_duration_s double precision
);


ALTER TABLE public.ops_turn_latency OWNER TO "ai-user";

--
-- Name: TABLE ops_turn_latency; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.response_key; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.turn_revision; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.turn_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.source; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.smart_status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.e2e_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.stt_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.llm_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.tts_ttfa_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.vad_decision_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.hold_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.logged_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.raw_offset; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.ingested_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.instance_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_turn_latency.audio_duration_s; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: ops_workload; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.ops_workload (
    id integer NOT NULL,
    machine_id character varying(64) NOT NULL,
    kind character varying(16) DEFAULT 'pipeline'::character varying NOT NULL,
    engine character varying(64) DEFAULT ''::character varying NOT NULL,
    model character varying(512) DEFAULT ''::character varying NOT NULL,
    port integer,
    listen_addr character varying(64) DEFAULT ''::character varying NOT NULL,
    public_addr character varying(64) DEFAULT ''::character varying NOT NULL,
    vram_gb double precision,
    health_path character varying(255) DEFAULT ''::character varying NOT NULL,
    health_interval_s integer DEFAULT 30 NOT NULL,
    note character varying(255) DEFAULT ''::character varying NOT NULL,
    state character varying(16) DEFAULT ''::character varying NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    params_json json DEFAULT '{}'::json NOT NULL
);


ALTER TABLE public.ops_workload OWNER TO "ai-user";

--
-- Name: TABLE ops_workload; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.kind; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.engine; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.model; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.port; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.listen_addr; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.public_addr; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.vram_gb; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.health_path; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.health_interval_s; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.note; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.state; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN ops_workload.params_json; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: param_audit_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_audit_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_audit_id_seq OWNER TO "ai-user";

--
-- Name: param_audit_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_audit_id_seq OWNED BY public.ops_audit.id;


--
-- Name: param_backend_metric_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_backend_metric_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_backend_metric_id_seq OWNER TO "ai-user";

--
-- Name: param_backend_metric_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_backend_metric_id_seq OWNED BY public.ops_backend_metric.id;


--
-- Name: param_cluster_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_cluster_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_cluster_id_seq OWNER TO "ai-user";

--
-- Name: param_cluster_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_cluster_id_seq OWNED BY public.bas_cluster.id;


--
-- Name: param_config_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_config_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_config_id_seq OWNER TO "ai-user";

--
-- Name: param_config_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_config_id_seq OWNED BY public.cfg_config.id;


--
-- Name: param_front_setting_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_front_setting_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_front_setting_id_seq OWNER TO "ai-user";

--
-- Name: param_front_setting_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_front_setting_id_seq OWNED BY public.cfg_front_setting.id;


--
-- Name: param_instance_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_instance_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_instance_id_seq OWNER TO "ai-user";

--
-- Name: param_instance_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_instance_id_seq OWNED BY public.bas_instance.id;


--
-- Name: param_instance_metric_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_instance_metric_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_instance_metric_id_seq OWNER TO "ai-user";

--
-- Name: param_instance_metric_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_instance_metric_id_seq OWNED BY public.ops_instance_metric.id;


--
-- Name: param_instance_runtime_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_instance_runtime_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_instance_runtime_id_seq OWNER TO "ai-user";

--
-- Name: param_instance_runtime_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_instance_runtime_id_seq OWNED BY public.ops_instance_runtime.id;


--
-- Name: param_lb_route_log_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_lb_route_log_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_lb_route_log_id_seq OWNER TO "ai-user";

--
-- Name: param_lb_route_log_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_lb_route_log_id_seq OWNED BY public.ops_lb_route_log.id;


--
-- Name: param_lb_rule_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_lb_rule_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_lb_rule_id_seq OWNER TO "ai-user";

--
-- Name: param_lb_rule_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_lb_rule_id_seq OWNED BY public.ops_lb_rule.id;


--
-- Name: param_machine_command_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_machine_command_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_machine_command_id_seq OWNER TO "ai-user";

--
-- Name: param_machine_command_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_machine_command_id_seq OWNED BY public.ops_machine_command.id;


--
-- Name: param_machine_config_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_machine_config_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_machine_config_id_seq OWNER TO "ai-user";

--
-- Name: param_machine_config_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_machine_config_id_seq OWNED BY public.cfg_machine_value.id;


--
-- Name: param_machine_draft_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_machine_draft_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_machine_draft_id_seq OWNER TO "ai-user";

--
-- Name: param_machine_draft_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_machine_draft_id_seq OWNED BY public.cfg_machine_draft.id;


--
-- Name: param_machine_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_machine_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_machine_id_seq OWNER TO "ai-user";

--
-- Name: param_machine_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_machine_id_seq OWNED BY public.bas_machine.id;


--
-- Name: param_machine_workload_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_machine_workload_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_machine_workload_id_seq OWNER TO "ai-user";

--
-- Name: param_machine_workload_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_machine_workload_id_seq OWNED BY public.ops_workload.id;


--
-- Name: param_proxy_metric_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_proxy_metric_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_proxy_metric_id_seq OWNER TO "ai-user";

--
-- Name: param_proxy_metric_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_proxy_metric_id_seq OWNED BY public.ops_proxy_metric.id;


--
-- Name: sess_clip; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.sess_clip (
    id integer NOT NULL,
    session_id integer NOT NULL,
    message_ordinal integer DEFAULT 0 NOT NULL,
    role character varying(16) NOT NULL,
    item_ref character varying(128) DEFAULT ''::character varying NOT NULL,
    mime character varying(64) DEFAULT 'audio/wav'::character varying NOT NULL,
    sample_rate integer DEFAULT 24000 NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL,
    size_bytes integer DEFAULT 0 NOT NULL,
    data bytea NOT NULL,
    created_at timestamp with time zone NOT NULL
);


ALTER TABLE public.sess_clip OWNER TO "ai-user";

--
-- Name: TABLE sess_clip; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.session_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.message_ordinal; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.role; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.item_ref; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.mime; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.sample_rate; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.duration_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.size_bytes; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.data; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_clip.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: param_session_clip_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_session_clip_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_session_clip_id_seq OWNER TO "ai-user";

--
-- Name: param_session_clip_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_session_clip_id_seq OWNED BY public.sess_clip.id;


--
-- Name: sess_message; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.sess_message (
    id integer NOT NULL,
    session_id integer NOT NULL,
    ordinal integer DEFAULT 0 NOT NULL,
    role character varying(16) NOT NULL,
    type character varying(16) DEFAULT 'text'::character varying NOT NULL,
    content text NOT NULL,
    interrupted boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone NOT NULL,
    status character varying(16) DEFAULT 'ok'::character varying NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL
);


ALTER TABLE public.sess_message OWNER TO "ai-user";

--
-- Name: TABLE sess_message; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_message.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_message.session_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_message.ordinal; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_message.role; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_message.type; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_message.content; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_message.interrupted; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_message.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_message.status; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_message.duration_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: param_session_message_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_session_message_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_session_message_id_seq OWNER TO "ai-user";

--
-- Name: param_session_message_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_session_message_id_seq OWNED BY public.sess_message.id;


--
-- Name: sess_record; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.sess_record (
    id integer NOT NULL,
    user_id character varying(64),
    title character varying(200) DEFAULT ''::character varying NOT NULL,
    note character varying(500) DEFAULT ''::character varying NOT NULL,
    pipeline_session_id character varying(128) DEFAULT ''::character varying NOT NULL,
    instance_id character varying(100) DEFAULT ''::character varying,
    node character varying(100) DEFAULT ''::character varying NOT NULL,
    state character varying(16) DEFAULT 'done'::character varying NOT NULL,
    turns integer DEFAULT 0 NOT NULL,
    duration_ms integer DEFAULT 0 NOT NULL,
    ttfa_ms integer,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.sess_record OWNER TO "ai-user";

--
-- Name: TABLE sess_record; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.user_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.title; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.note; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.pipeline_session_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.instance_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.node; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.state; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.turns; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.duration_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.ttfa_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN sess_record.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: param_session_record_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_session_record_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_session_record_id_seq OWNER TO "ai-user";

--
-- Name: param_session_record_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_session_record_id_seq OWNED BY public.sess_record.id;


--
-- Name: param_template_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_template_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_template_id_seq OWNER TO "ai-user";

--
-- Name: param_template_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_template_id_seq OWNED BY public.cfg_template.id;


--
-- Name: param_token_metric_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_token_metric_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_token_metric_id_seq OWNER TO "ai-user";

--
-- Name: param_token_metric_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_token_metric_id_seq OWNED BY public.ops_token_metric.id;


--
-- Name: param_user_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.param_user_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.param_user_id_seq OWNER TO "ai-user";

--
-- Name: param_user_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.param_user_id_seq OWNED BY public.bas_user.id;


--
-- Name: pipe_draft; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.pipe_draft (
    id integer NOT NULL,
    profile character varying(64) NOT NULL,
    base_version integer DEFAULT 0 NOT NULL,
    revision integer DEFAULT 1 NOT NULL,
    schema_version integer NOT NULL,
    document json NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    patch json DEFAULT '{}'::json NOT NULL
);


ALTER TABLE public.pipe_draft OWNER TO "ai-user";

--
-- Name: TABLE pipe_draft; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_draft.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_draft.profile; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_draft.base_version; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_draft.revision; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_draft.schema_version; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_draft.document; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_draft.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_draft.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_draft.patch; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: pipe_engine_snapshot; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.pipe_engine_snapshot (
    id integer NOT NULL,
    machine_id character varying(64) NOT NULL,
    pipeline_version character varying(64) DEFAULT ''::character varying NOT NULL,
    generated_at character varying(40) DEFAULT ''::character varying NOT NULL,
    digest character varying(64) DEFAULT ''::character varying NOT NULL,
    catalog json NOT NULL,
    graph json NOT NULL,
    engine_info json NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    payload_digest character varying(64) DEFAULT ''::character varying NOT NULL,
    state character varying(16) DEFAULT 'ok'::character varying NOT NULL,
    reported_at timestamp with time zone
);


ALTER TABLE public.pipe_engine_snapshot OWNER TO "ai-user";

--
-- Name: TABLE pipe_engine_snapshot; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.machine_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.pipeline_version; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.generated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.digest; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.catalog; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.graph; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.engine_info; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.payload_digest; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.state; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_engine_snapshot.reported_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: pipe_pipeline; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.pipe_pipeline (
    id integer NOT NULL,
    name character varying(128) NOT NULL,
    description character varying(500),
    is_template boolean DEFAULT false NOT NULL,
    template_id integer,
    profile character varying(64),
    schema_version integer DEFAULT 2 NOT NULL,
    base_version integer,
    revision integer DEFAULT 1 NOT NULL,
    document json,
    patch json DEFAULT '{}'::json NOT NULL,
    created_by character varying(64) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    scene character varying(32)
);


ALTER TABLE public.pipe_pipeline OWNER TO "ai-user";

--
-- Name: pipe_pipeline_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.pipe_pipeline_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.pipe_pipeline_id_seq OWNER TO "ai-user";

--
-- Name: pipe_pipeline_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.pipe_pipeline_id_seq OWNED BY public.pipe_pipeline.id;


--
-- Name: pipe_pipeline_model; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.pipe_pipeline_model (
    id integer NOT NULL,
    pipeline_id integer NOT NULL,
    block_id character varying(64) NOT NULL,
    kind character varying(16) DEFAULT ''::character varying NOT NULL,
    backend_name character varying(128) DEFAULT ''::character varying NOT NULL,
    model_id character varying(128),
    params json DEFAULT '{}'::json NOT NULL,
    recommended json DEFAULT '{}'::json NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.pipe_pipeline_model OWNER TO "ai-user";

--
-- Name: pipe_pipeline_model_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.pipe_pipeline_model_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.pipe_pipeline_model_id_seq OWNER TO "ai-user";

--
-- Name: pipe_pipeline_model_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.pipe_pipeline_model_id_seq OWNED BY public.pipe_pipeline_model.id;


--
-- Name: pipe_pipeline_service; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.pipe_pipeline_service (
    id integer NOT NULL,
    pipeline_id integer NOT NULL,
    target character varying(128) NOT NULL,
    service_id character varying(128),
    params json DEFAULT '{}'::json NOT NULL,
    recommended json DEFAULT '{}'::json NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.pipe_pipeline_service OWNER TO "ai-user";

--
-- Name: pipe_pipeline_service_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.pipe_pipeline_service_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.pipe_pipeline_service_id_seq OWNER TO "ai-user";

--
-- Name: pipe_pipeline_service_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.pipe_pipeline_service_id_seq OWNED BY public.pipe_pipeline_service.id;


--
-- Name: pipe_turn_event; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.pipe_turn_event (
    id integer NOT NULL,
    instance_id character varying(64) NOT NULL,
    conn_id character varying(96) NOT NULL,
    unit integer,
    seq bigint NOT NULL,
    ts_mono_ms bigint,
    ts_wall_ms bigint,
    turn_id character varying(96),
    rev integer,
    node_id character varying(64),
    response_key character varying(96),
    kind character varying(48) NOT NULL,
    reason character varying(128),
    detail json,
    ingested_at timestamp with time zone NOT NULL
);


ALTER TABLE public.pipe_turn_event OWNER TO "ai-user";

--
-- Name: TABLE pipe_turn_event; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.instance_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.conn_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.unit; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.seq; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.ts_mono_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.ts_wall_ms; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.turn_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.rev; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.node_id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.response_key; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.kind; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.reason; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.detail; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN pipe_turn_event.ingested_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: pipeline_draft_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.pipeline_draft_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.pipeline_draft_id_seq OWNER TO "ai-user";

--
-- Name: pipeline_draft_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.pipeline_draft_id_seq OWNED BY public.pipe_draft.id;


--
-- Name: pipeline_engine_snapshot_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.pipeline_engine_snapshot_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.pipeline_engine_snapshot_id_seq OWNER TO "ai-user";

--
-- Name: pipeline_engine_snapshot_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.pipeline_engine_snapshot_id_seq OWNED BY public.pipe_engine_snapshot.id;


--
-- Name: pipeline_turn_event_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.pipeline_turn_event_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.pipeline_turn_event_id_seq OWNER TO "ai-user";

--
-- Name: pipeline_turn_event_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.pipeline_turn_event_id_seq OWNED BY public.pipe_turn_event.id;


--
-- Name: service_registry_id_seq; Type: SEQUENCE; Schema: public; Owner: ai-user
--

CREATE SEQUENCE public.service_registry_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.service_registry_id_seq OWNER TO "ai-user";

--
-- Name: service_registry_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: ai-user
--

ALTER SEQUENCE public.service_registry_id_seq OWNED BY public.mdl_service.id;


--
-- Name: tool_definition; Type: TABLE; Schema: public; Owner: ai-user
--

CREATE TABLE public.tool_definition (
    id character varying(64) NOT NULL,
    name character varying(128) NOT NULL,
    type character varying(32) NOT NULL,
    description character varying(512) DEFAULT ''::character varying NOT NULL,
    endpoint character varying(512) DEFAULT ''::character varying NOT NULL,
    method character varying(8) DEFAULT 'GET'::character varying NOT NULL,
    scope character varying(16) DEFAULT 'global'::character varying NOT NULL,
    enabled boolean DEFAULT true NOT NULL,
    builtin boolean DEFAULT false NOT NULL,
    owner character varying(64) DEFAULT ''::character varying NOT NULL,
    params json DEFAULT '[]'::json NOT NULL,
    config json DEFAULT '{}'::json NOT NULL,
    created_by character varying(64) DEFAULT ''::character varying NOT NULL,
    updated_by character varying(64) DEFAULT ''::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.tool_definition OWNER TO "ai-user";

--
-- Name: TABLE tool_definition; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.id; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.name; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.type; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.description; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.endpoint; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.method; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.scope; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.enabled; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.builtin; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.owner; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.params; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.config; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.created_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.updated_by; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.created_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: COLUMN tool_definition.updated_at; Type: COMMENT; Schema: public; Owner: ai-user
--



--
-- Name: bas_cluster id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_cluster ALTER COLUMN id SET DEFAULT nextval('public.param_cluster_id_seq'::regclass);


--
-- Name: bas_instance id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_instance ALTER COLUMN id SET DEFAULT nextval('public.param_instance_id_seq'::regclass);


--
-- Name: bas_machine id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_machine ALTER COLUMN id SET DEFAULT nextval('public.param_machine_id_seq'::regclass);


--
-- Name: bas_user id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_user ALTER COLUMN id SET DEFAULT nextval('public.param_user_id_seq'::regclass);


--
-- Name: cb_delivery_log id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cb_delivery_log ALTER COLUMN id SET DEFAULT nextval('public.callback_delivery_log_id_seq'::regclass);


--
-- Name: cb_target id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cb_target ALTER COLUMN id SET DEFAULT nextval('public.callback_target_id_seq'::regclass);


--
-- Name: cfg_config id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_config ALTER COLUMN id SET DEFAULT nextval('public.param_config_id_seq'::regclass);


--
-- Name: cfg_front_setting id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_front_setting ALTER COLUMN id SET DEFAULT nextval('public.param_front_setting_id_seq'::regclass);


--
-- Name: cfg_machine_draft id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_machine_draft ALTER COLUMN id SET DEFAULT nextval('public.param_machine_draft_id_seq'::regclass);


--
-- Name: cfg_machine_value id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_machine_value ALTER COLUMN id SET DEFAULT nextval('public.param_machine_config_id_seq'::regclass);


--
-- Name: cfg_template id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_template ALTER COLUMN id SET DEFAULT nextval('public.param_template_id_seq'::regclass);


--
-- Name: deploy_agent_sync_run id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.deploy_agent_sync_run ALTER COLUMN id SET DEFAULT nextval('public.deploy_agent_sync_run_id_seq'::regclass);


--
-- Name: mdl_backend id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_backend ALTER COLUMN id SET DEFAULT nextval('public.model_backend_id_seq'::regclass);


--
-- Name: mdl_card id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_card ALTER COLUMN id SET DEFAULT nextval('public.model_card_id_seq'::regclass);


--
-- Name: mdl_deployment id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_deployment ALTER COLUMN id SET DEFAULT nextval('public.model_deployment_id_seq'::regclass);


--
-- Name: mdl_service id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_service ALTER COLUMN id SET DEFAULT nextval('public.service_registry_id_seq'::regclass);


--
-- Name: ops_audit id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_audit ALTER COLUMN id SET DEFAULT nextval('public.param_audit_id_seq'::regclass);


--
-- Name: ops_backend_metric id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_backend_metric ALTER COLUMN id SET DEFAULT nextval('public.param_backend_metric_id_seq'::regclass);


--
-- Name: ops_instance_metric id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_instance_metric ALTER COLUMN id SET DEFAULT nextval('public.param_instance_metric_id_seq'::regclass);


--
-- Name: ops_instance_runtime id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_instance_runtime ALTER COLUMN id SET DEFAULT nextval('public.param_instance_runtime_id_seq'::regclass);


--
-- Name: ops_lb_route_log id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_route_log ALTER COLUMN id SET DEFAULT nextval('public.param_lb_route_log_id_seq'::regclass);


--
-- Name: ops_lb_rule id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_rule ALTER COLUMN id SET DEFAULT nextval('public.param_lb_rule_id_seq'::regclass);


--
-- Name: ops_machine_command id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_machine_command ALTER COLUMN id SET DEFAULT nextval('public.param_machine_command_id_seq'::regclass);


--
-- Name: ops_proxy_metric id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_proxy_metric ALTER COLUMN id SET DEFAULT nextval('public.param_proxy_metric_id_seq'::regclass);


--
-- Name: ops_token_metric id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_token_metric ALTER COLUMN id SET DEFAULT nextval('public.param_token_metric_id_seq'::regclass);


--
-- Name: ops_workload id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_workload ALTER COLUMN id SET DEFAULT nextval('public.param_machine_workload_id_seq'::regclass);


--
-- Name: pipe_draft id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_draft ALTER COLUMN id SET DEFAULT nextval('public.pipeline_draft_id_seq'::regclass);


--
-- Name: pipe_engine_snapshot id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_engine_snapshot ALTER COLUMN id SET DEFAULT nextval('public.pipeline_engine_snapshot_id_seq'::regclass);


--
-- Name: pipe_pipeline id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline ALTER COLUMN id SET DEFAULT nextval('public.pipe_pipeline_id_seq'::regclass);


--
-- Name: pipe_pipeline_model id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline_model ALTER COLUMN id SET DEFAULT nextval('public.pipe_pipeline_model_id_seq'::regclass);


--
-- Name: pipe_pipeline_service id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline_service ALTER COLUMN id SET DEFAULT nextval('public.pipe_pipeline_service_id_seq'::regclass);


--
-- Name: pipe_turn_event id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_turn_event ALTER COLUMN id SET DEFAULT nextval('public.pipeline_turn_event_id_seq'::regclass);


--
-- Name: sess_clip id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.sess_clip ALTER COLUMN id SET DEFAULT nextval('public.param_session_clip_id_seq'::regclass);


--
-- Name: sess_message id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.sess_message ALTER COLUMN id SET DEFAULT nextval('public.param_session_message_id_seq'::regclass);


--
-- Name: sess_record id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.sess_record ALTER COLUMN id SET DEFAULT nextval('public.param_session_record_id_seq'::regclass);


--
-- Name: tool_calendar_event id; Type: DEFAULT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.tool_calendar_event ALTER COLUMN id SET DEFAULT nextval('public.ai_console_calendar_event_id_seq'::regclass);


--
-- Name: tool_calendar_event ai_console_calendar_event_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.tool_calendar_event
    ADD CONSTRAINT ai_console_calendar_event_pkey PRIMARY KEY (id);


--
-- Name: tool_definition ai_console_tool_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.tool_definition
    ADD CONSTRAINT ai_console_tool_pkey PRIMARY KEY (id);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: cb_delivery_log callback_delivery_log_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cb_delivery_log
    ADD CONSTRAINT callback_delivery_log_pkey PRIMARY KEY (id);


--
-- Name: cb_target callback_target_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cb_target
    ADD CONSTRAINT callback_target_pkey PRIMARY KEY (id);


--
-- Name: mdl_backend model_backend_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_backend
    ADD CONSTRAINT model_backend_pkey PRIMARY KEY (id);


--
-- Name: mdl_card model_card_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_card
    ADD CONSTRAINT model_card_pkey PRIMARY KEY (id);


--
-- Name: mdl_deployment model_deployment_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_deployment
    ADD CONSTRAINT model_deployment_pkey PRIMARY KEY (id);


--
-- Name: cfg_agent_config_version param_agent_config_version_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_agent_config_version
    ADD CONSTRAINT param_agent_config_version_pkey PRIMARY KEY (machine_id, config_version);


--
-- Name: ops_allocator_lease param_allocator_lease_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_allocator_lease
    ADD CONSTRAINT param_allocator_lease_pkey PRIMARY KEY (lease_key);


--
-- Name: ops_audit param_audit_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_audit
    ADD CONSTRAINT param_audit_pkey PRIMARY KEY (id);


--
-- Name: ops_backend_metric param_backend_metric_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_backend_metric
    ADD CONSTRAINT param_backend_metric_pkey PRIMARY KEY (id);


--
-- Name: bas_cluster param_cluster_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_cluster
    ADD CONSTRAINT param_cluster_pkey PRIMARY KEY (id);


--
-- Name: cfg_config param_config_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_config
    ADD CONSTRAINT param_config_pkey PRIMARY KEY (id);


--
-- Name: cfg_front_setting param_front_setting_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_front_setting
    ADD CONSTRAINT param_front_setting_pkey PRIMARY KEY (id);


--
-- Name: ops_instance_metric param_instance_metric_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_instance_metric
    ADD CONSTRAINT param_instance_metric_pkey PRIMARY KEY (id);


--
-- Name: bas_instance param_instance_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_instance
    ADD CONSTRAINT param_instance_pkey PRIMARY KEY (id);


--
-- Name: ops_instance_runtime param_instance_runtime_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_instance_runtime
    ADD CONSTRAINT param_instance_runtime_pkey PRIMARY KEY (id);


--
-- Name: ops_lb_affinity param_lb_affinity_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_affinity
    ADD CONSTRAINT param_lb_affinity_pkey PRIMARY KEY (affinity_key);


--
-- Name: ops_lb_route_log param_lb_route_log_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_route_log
    ADD CONSTRAINT param_lb_route_log_pkey PRIMARY KEY (id);


--
-- Name: ops_lb_rule param_lb_rule_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_rule
    ADD CONSTRAINT param_lb_rule_pkey PRIMARY KEY (id);


--
-- Name: ops_machine_command param_machine_command_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_machine_command
    ADD CONSTRAINT param_machine_command_pkey PRIMARY KEY (id);


--
-- Name: cfg_machine_value param_machine_config_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_machine_value
    ADD CONSTRAINT param_machine_config_pkey PRIMARY KEY (id);


--
-- Name: cfg_machine_draft param_machine_draft_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_machine_draft
    ADD CONSTRAINT param_machine_draft_pkey PRIMARY KEY (id);


--
-- Name: bas_machine param_machine_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_machine
    ADD CONSTRAINT param_machine_pkey PRIMARY KEY (id);


--
-- Name: ops_workload param_machine_workload_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_workload
    ADD CONSTRAINT param_machine_workload_pkey PRIMARY KEY (id);


--
-- Name: ops_proxy_metric param_proxy_metric_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_proxy_metric
    ADD CONSTRAINT param_proxy_metric_pkey PRIMARY KEY (id);


--
-- Name: sess_clip param_session_clip_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.sess_clip
    ADD CONSTRAINT param_session_clip_pkey PRIMARY KEY (id);


--
-- Name: sess_message param_session_message_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.sess_message
    ADD CONSTRAINT param_session_message_pkey PRIMARY KEY (id);


--
-- Name: sess_record param_session_record_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.sess_record
    ADD CONSTRAINT param_session_record_pkey PRIMARY KEY (id);


--
-- Name: cfg_template param_template_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_template
    ADD CONSTRAINT param_template_pkey PRIMARY KEY (id);


--
-- Name: ops_token_metric param_token_metric_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_token_metric
    ADD CONSTRAINT param_token_metric_pkey PRIMARY KEY (id);


--
-- Name: bas_user param_user_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_user
    ADD CONSTRAINT param_user_pkey PRIMARY KEY (id);


--
-- Name: bas_user param_user_username_key; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_user
    ADD CONSTRAINT param_user_username_key UNIQUE (username);


--
-- Name: pipe_draft pipeline_draft_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_draft
    ADD CONSTRAINT pipeline_draft_pkey PRIMARY KEY (id);


--
-- Name: pipe_engine_snapshot pipeline_engine_snapshot_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_engine_snapshot
    ADD CONSTRAINT pipeline_engine_snapshot_pkey PRIMARY KEY (id);


--
-- Name: pipe_turn_event pipeline_turn_event_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_turn_event
    ADD CONSTRAINT pipeline_turn_event_pkey PRIMARY KEY (id);


--
-- Name: deploy_agent_sync_run pk_deploy_agent_sync_run; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.deploy_agent_sync_run
    ADD CONSTRAINT pk_deploy_agent_sync_run PRIMARY KEY (id);


--
-- Name: pipe_pipeline pk_pipe_pipeline; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline
    ADD CONSTRAINT pk_pipe_pipeline PRIMARY KEY (id);


--
-- Name: pipe_pipeline_model pk_pipe_pipeline_model; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline_model
    ADD CONSTRAINT pk_pipe_pipeline_model PRIMARY KEY (id);


--
-- Name: pipe_pipeline_service pk_pipe_pipeline_service; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline_service
    ADD CONSTRAINT pk_pipe_pipeline_service PRIMARY KEY (id);


--
-- Name: mdl_service service_registry_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_service
    ADD CONSTRAINT service_registry_pkey PRIMARY KEY (id);


--
-- Name: ops_turn_latency turn_latency_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_turn_latency
    ADD CONSTRAINT turn_latency_pkey PRIMARY KEY (response_key, turn_revision);


--
-- Name: tool_definition uq_ai_console_tool_name; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.tool_definition
    ADD CONSTRAINT uq_ai_console_tool_name UNIQUE (name);


--
-- Name: cb_target uq_callback_target_name; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cb_target
    ADD CONSTRAINT uq_callback_target_name UNIQUE (name);


--
-- Name: mdl_backend uq_model_backend_name; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_backend
    ADD CONSTRAINT uq_model_backend_name UNIQUE (backend_name);


--
-- Name: mdl_card uq_model_card_id; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_card
    ADD CONSTRAINT uq_model_card_id UNIQUE (model_id);


--
-- Name: mdl_deployment uq_model_deployment_triple; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_deployment
    ADD CONSTRAINT uq_model_deployment_triple UNIQUE (machine_id, model_card_id, service_id);


--
-- Name: bas_cluster uq_param_cluster_name; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_cluster
    ADD CONSTRAINT uq_param_cluster_name UNIQUE (name);


--
-- Name: cfg_config uq_param_config_key; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_config
    ADD CONSTRAINT uq_param_config_key UNIQUE (config_key);


--
-- Name: cfg_front_setting uq_param_front_setting_key; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_front_setting
    ADD CONSTRAINT uq_param_front_setting_key UNIQUE (config_key);


--
-- Name: bas_instance uq_param_instance_instance_id; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_instance
    ADD CONSTRAINT uq_param_instance_instance_id UNIQUE (instance_id);


--
-- Name: ops_instance_runtime uq_param_instance_runtime_instance_id; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_instance_runtime
    ADD CONSTRAINT uq_param_instance_runtime_instance_id UNIQUE (instance_id);


--
-- Name: ops_lb_rule uq_param_lb_rule_name; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_rule
    ADD CONSTRAINT uq_param_lb_rule_name UNIQUE (name);


--
-- Name: ops_machine_command uq_param_machine_command_command_id; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_machine_command
    ADD CONSTRAINT uq_param_machine_command_command_id UNIQUE (command_id);


--
-- Name: cfg_machine_value uq_param_machine_config_key; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_machine_value
    ADD CONSTRAINT uq_param_machine_config_key UNIQUE (machine_id, param_key);


--
-- Name: cfg_machine_draft uq_param_machine_draft_key; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_machine_draft
    ADD CONSTRAINT uq_param_machine_draft_key UNIQUE (machine_id, param_key);


--
-- Name: bas_machine uq_param_machine_machine_id; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_machine
    ADD CONSTRAINT uq_param_machine_machine_id UNIQUE (machine_id);


--
-- Name: bas_machine uq_param_machine_register_code_hash; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_machine
    ADD CONSTRAINT uq_param_machine_register_code_hash UNIQUE (register_code_hash);


--
-- Name: bas_machine uq_param_machine_token_hash; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_machine
    ADD CONSTRAINT uq_param_machine_token_hash UNIQUE (token_hash);


--
-- Name: cfg_template uq_param_template_name; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_template
    ADD CONSTRAINT uq_param_template_name UNIQUE (name);


--
-- Name: pipe_pipeline_model uq_pipe_pipeline_model_block; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline_model
    ADD CONSTRAINT uq_pipe_pipeline_model_block UNIQUE (pipeline_id, block_id);


--
-- Name: pipe_pipeline uq_pipe_pipeline_name; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline
    ADD CONSTRAINT uq_pipe_pipeline_name UNIQUE (name);


--
-- Name: pipe_pipeline uq_pipe_pipeline_profile; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline
    ADD CONSTRAINT uq_pipe_pipeline_profile UNIQUE (profile);


--
-- Name: pipe_pipeline_service uq_pipe_pipeline_service_target; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline_service
    ADD CONSTRAINT uq_pipe_pipeline_service_target UNIQUE (pipeline_id, target);


--
-- Name: pipe_draft uq_pipeline_draft_profile; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_draft
    ADD CONSTRAINT uq_pipeline_draft_profile UNIQUE (profile);


--
-- Name: pipe_engine_snapshot uq_pipeline_snapshot_machine; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_engine_snapshot
    ADD CONSTRAINT uq_pipeline_snapshot_machine UNIQUE (machine_id);


--
-- Name: mdl_service uq_service_registry_id; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_service
    ADD CONSTRAINT uq_service_registry_id UNIQUE (service_id);


--
-- Name: bas_voice uq_voices_name; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_voice
    ADD CONSTRAINT uq_voices_name UNIQUE (name);


--
-- Name: bas_voice voices_pkey; Type: CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_voice
    ADD CONSTRAINT voices_pkey PRIMARY KEY (id);


--
-- Name: ix_ai_console_calendar_event_owner; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_ai_console_calendar_event_owner ON public.tool_calendar_event USING btree (owner);


--
-- Name: ix_ai_console_tool_owner; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_ai_console_tool_owner ON public.tool_definition USING btree (owner);


--
-- Name: ix_ai_console_tool_type; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_ai_console_tool_type ON public.tool_definition USING btree (type);


--
-- Name: ix_bas_voice_model_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_bas_voice_model_id ON public.bas_voice USING btree (model_id);


--
-- Name: ix_cdl_status; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_cdl_status ON public.cb_delivery_log USING btree (status);


--
-- Name: ix_cdl_target_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_cdl_target_id ON public.cb_delivery_log USING btree (target_id);


--
-- Name: ix_cdl_triggered_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_cdl_triggered_at ON public.cb_delivery_log USING btree (triggered_at);


--
-- Name: ix_deploy_agent_sync_run_machine_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_deploy_agent_sync_run_machine_id ON public.deploy_agent_sync_run USING btree (machine_id);


--
-- Name: ix_param_allocator_lease_expires_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_allocator_lease_expires_at ON public.ops_allocator_lease USING btree (expires_at);


--
-- Name: ix_param_allocator_lease_instance_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_allocator_lease_instance_id ON public.ops_allocator_lease USING btree (instance_id);


--
-- Name: ix_param_allocator_lease_state; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_allocator_lease_state ON public.ops_allocator_lease USING btree (state);


--
-- Name: ix_param_backend_metric_machine_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_backend_metric_machine_id ON public.ops_backend_metric USING btree (machine_id);


--
-- Name: ix_param_backend_metric_observed_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_backend_metric_observed_at ON public.ops_backend_metric USING btree (observed_at);


--
-- Name: ix_param_instance_cluster_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_instance_cluster_id ON public.bas_instance USING btree (cluster_id);


--
-- Name: ix_param_instance_metric_instance_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_instance_metric_instance_id ON public.ops_instance_metric USING btree (instance_id);


--
-- Name: ix_param_instance_metric_observed_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_instance_metric_observed_at ON public.ops_instance_metric USING btree (observed_at);


--
-- Name: ix_param_lb_affinity_expires_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_lb_affinity_expires_at ON public.ops_lb_affinity USING btree (expires_at);


--
-- Name: ix_param_lb_affinity_machine_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_lb_affinity_machine_id ON public.ops_lb_affinity USING btree (machine_id);


--
-- Name: ix_param_lb_route_log_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_lb_route_log_at ON public.ops_lb_route_log USING btree (at);


--
-- Name: ix_param_machine_cluster_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_machine_cluster_id ON public.bas_machine USING btree (cluster_id);


--
-- Name: ix_param_machine_command_expires_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_machine_command_expires_at ON public.ops_machine_command USING btree (expires_at);


--
-- Name: ix_param_machine_command_machine_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_machine_command_machine_id ON public.ops_machine_command USING btree (machine_id);


--
-- Name: ix_param_machine_command_status; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_machine_command_status ON public.ops_machine_command USING btree (status);


--
-- Name: ix_param_machine_config_machine_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_machine_config_machine_id ON public.cfg_machine_value USING btree (machine_id);


--
-- Name: ix_param_machine_draft_machine_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_machine_draft_machine_id ON public.cfg_machine_draft USING btree (machine_id);


--
-- Name: ix_param_machine_workload_machine_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_machine_workload_machine_id ON public.ops_workload USING btree (machine_id);


--
-- Name: ix_param_proxy_metric_instance_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_proxy_metric_instance_id ON public.ops_proxy_metric USING btree (instance_id);


--
-- Name: ix_param_proxy_metric_observed_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_proxy_metric_observed_at ON public.ops_proxy_metric USING btree (observed_at);


--
-- Name: ix_param_proxy_metric_service; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_proxy_metric_service ON public.ops_proxy_metric USING btree (service);


--
-- Name: ix_param_session_clip_session_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_session_clip_session_id ON public.sess_clip USING btree (session_id);


--
-- Name: ix_param_session_message_ordinal; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_session_message_ordinal ON public.sess_message USING btree (ordinal);


--
-- Name: ix_param_session_message_session_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_session_message_session_id ON public.sess_message USING btree (session_id);


--
-- Name: ix_param_session_record_created_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_session_record_created_at ON public.sess_record USING btree (created_at);


--
-- Name: ix_param_session_record_state; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_session_record_state ON public.sess_record USING btree (state);


--
-- Name: ix_param_session_record_user_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_session_record_user_id ON public.sess_record USING btree (user_id);


--
-- Name: ix_param_template_effect; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_template_effect ON public.cfg_template USING btree (effect);


--
-- Name: ix_param_template_platform; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_template_platform ON public.cfg_template USING btree (platform);


--
-- Name: ix_param_template_status; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_template_status ON public.cfg_template USING btree (status);


--
-- Name: ix_param_token_metric_machine_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_param_token_metric_machine_id ON public.ops_token_metric USING btree (machine_id);


--
-- Name: ix_pipeline_turn_event_conn_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_pipeline_turn_event_conn_id ON public.pipe_turn_event USING btree (conn_id);


--
-- Name: ix_pipeline_turn_event_ingested_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_pipeline_turn_event_ingested_at ON public.pipe_turn_event USING btree (ingested_at);


--
-- Name: ix_pipeline_turn_event_instance_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_pipeline_turn_event_instance_id ON public.pipe_turn_event USING btree (instance_id);


--
-- Name: ix_pipeline_turn_event_kind; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_pipeline_turn_event_kind ON public.pipe_turn_event USING btree (kind);


--
-- Name: ix_pipeline_turn_event_response_key; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_pipeline_turn_event_response_key ON public.pipe_turn_event USING btree (response_key);


--
-- Name: ix_pipeline_turn_event_seq; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_pipeline_turn_event_seq ON public.pipe_turn_event USING btree (seq);


--
-- Name: ix_pipeline_turn_event_turn_id; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_pipeline_turn_event_turn_id ON public.pipe_turn_event USING btree (turn_id);


--
-- Name: ix_turn_latency_logged_at; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_turn_latency_logged_at ON public.ops_turn_latency USING btree (logged_at);


--
-- Name: ix_voices_status; Type: INDEX; Schema: public; Owner: ai-user
--

CREATE INDEX ix_voices_status ON public.bas_voice USING btree (status);


--
-- Name: cb_delivery_log callback_delivery_log_target_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cb_delivery_log
    ADD CONSTRAINT callback_delivery_log_target_id_fkey FOREIGN KEY (target_id) REFERENCES public.cb_target(id) ON DELETE SET NULL;


--
-- Name: bas_instance fk_bas_instance_cluster_id_bas_cluster; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_instance
    ADD CONSTRAINT fk_bas_instance_cluster_id_bas_cluster FOREIGN KEY (cluster_id) REFERENCES public.bas_cluster(name) ON DELETE RESTRICT;


--
-- Name: bas_instance fk_bas_instance_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_instance
    ADD CONSTRAINT fk_bas_instance_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE SET NULL;


--
-- Name: bas_machine fk_bas_machine_cluster_id_bas_cluster; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.bas_machine
    ADD CONSTRAINT fk_bas_machine_cluster_id_bas_cluster FOREIGN KEY (cluster_id) REFERENCES public.bas_cluster(name) ON DELETE RESTRICT;


--
-- Name: cfg_agent_config_version fk_cfg_agent_config_version_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_agent_config_version
    ADD CONSTRAINT fk_cfg_agent_config_version_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE CASCADE;


--
-- Name: cfg_machine_draft fk_cfg_machine_draft_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_machine_draft
    ADD CONSTRAINT fk_cfg_machine_draft_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE CASCADE;


--
-- Name: cfg_machine_value fk_cfg_machine_value_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.cfg_machine_value
    ADD CONSTRAINT fk_cfg_machine_value_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE CASCADE;


--
-- Name: deploy_agent_sync_run fk_deploy_agent_sync_run_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.deploy_agent_sync_run
    ADD CONSTRAINT fk_deploy_agent_sync_run_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE CASCADE;


--
-- Name: mdl_card fk_mdl_card_backend_name_mdl_backend; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_card
    ADD CONSTRAINT fk_mdl_card_backend_name_mdl_backend FOREIGN KEY (backend_name) REFERENCES public.mdl_backend(backend_name) ON DELETE SET NULL;


--
-- Name: mdl_deployment fk_mdl_deployment_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_deployment
    ADD CONSTRAINT fk_mdl_deployment_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE CASCADE;


--
-- Name: mdl_deployment fk_mdl_deployment_model_card_id_mdl_card; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_deployment
    ADD CONSTRAINT fk_mdl_deployment_model_card_id_mdl_card FOREIGN KEY (model_card_id) REFERENCES public.mdl_card(model_id) ON DELETE CASCADE;


--
-- Name: mdl_deployment fk_mdl_deployment_service_id_mdl_service; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_deployment
    ADD CONSTRAINT fk_mdl_deployment_service_id_mdl_service FOREIGN KEY (service_id) REFERENCES public.mdl_service(service_id) ON DELETE CASCADE;


--
-- Name: mdl_service fk_mdl_service_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_service
    ADD CONSTRAINT fk_mdl_service_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE SET NULL;


--
-- Name: mdl_service fk_mdl_service_model_card_id_mdl_card; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.mdl_service
    ADD CONSTRAINT fk_mdl_service_model_card_id_mdl_card FOREIGN KEY (model_card_id) REFERENCES public.mdl_card(model_id) ON DELETE SET NULL;


--
-- Name: ops_allocator_lease fk_ops_allocator_lease_instance_id_bas_instance; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_allocator_lease
    ADD CONSTRAINT fk_ops_allocator_lease_instance_id_bas_instance FOREIGN KEY (instance_id) REFERENCES public.bas_instance(instance_id) ON DELETE CASCADE;


--
-- Name: ops_backend_metric fk_ops_backend_metric_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_backend_metric
    ADD CONSTRAINT fk_ops_backend_metric_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE CASCADE;


--
-- Name: ops_instance_metric fk_ops_instance_metric_instance_id_bas_instance; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_instance_metric
    ADD CONSTRAINT fk_ops_instance_metric_instance_id_bas_instance FOREIGN KEY (instance_id) REFERENCES public.bas_instance(instance_id) ON DELETE CASCADE;


--
-- Name: ops_instance_runtime fk_ops_instance_runtime_instance_id_bas_instance; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_instance_runtime
    ADD CONSTRAINT fk_ops_instance_runtime_instance_id_bas_instance FOREIGN KEY (instance_id) REFERENCES public.bas_instance(instance_id) ON DELETE CASCADE;


--
-- Name: ops_lb_affinity fk_ops_lb_affinity_instance_id_bas_instance; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_affinity
    ADD CONSTRAINT fk_ops_lb_affinity_instance_id_bas_instance FOREIGN KEY (instance_id) REFERENCES public.bas_instance(instance_id) ON DELETE SET NULL;


--
-- Name: ops_lb_affinity fk_ops_lb_affinity_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_affinity
    ADD CONSTRAINT fk_ops_lb_affinity_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE SET NULL;


--
-- Name: ops_lb_affinity fk_ops_lb_affinity_rule_id_ops_lb_rule; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_affinity
    ADD CONSTRAINT fk_ops_lb_affinity_rule_id_ops_lb_rule FOREIGN KEY (rule_id) REFERENCES public.ops_lb_rule(id) ON DELETE SET NULL;


--
-- Name: ops_lb_route_log fk_ops_lb_route_log_instance_id_bas_instance; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_route_log
    ADD CONSTRAINT fk_ops_lb_route_log_instance_id_bas_instance FOREIGN KEY (instance_id) REFERENCES public.bas_instance(instance_id) ON DELETE SET NULL;


--
-- Name: ops_lb_route_log fk_ops_lb_route_log_rule_id_ops_lb_rule; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_lb_route_log
    ADD CONSTRAINT fk_ops_lb_route_log_rule_id_ops_lb_rule FOREIGN KEY (rule_id) REFERENCES public.ops_lb_rule(id) ON DELETE SET NULL;


--
-- Name: ops_machine_command fk_ops_machine_command_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_machine_command
    ADD CONSTRAINT fk_ops_machine_command_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE CASCADE;


--
-- Name: ops_proxy_metric fk_ops_proxy_metric_instance_id_bas_instance; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_proxy_metric
    ADD CONSTRAINT fk_ops_proxy_metric_instance_id_bas_instance FOREIGN KEY (instance_id) REFERENCES public.bas_instance(instance_id) ON DELETE CASCADE;


--
-- Name: ops_token_metric fk_ops_token_metric_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_token_metric
    ADD CONSTRAINT fk_ops_token_metric_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE CASCADE;


--
-- Name: ops_token_metric fk_ops_token_metric_workload_id_ops_workload; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_token_metric
    ADD CONSTRAINT fk_ops_token_metric_workload_id_ops_workload FOREIGN KEY (workload_id) REFERENCES public.ops_workload(id) ON DELETE SET NULL;


--
-- Name: ops_turn_latency fk_ops_turn_latency_instance_id_bas_instance; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_turn_latency
    ADD CONSTRAINT fk_ops_turn_latency_instance_id_bas_instance FOREIGN KEY (instance_id) REFERENCES public.bas_instance(instance_id) ON DELETE SET NULL;


--
-- Name: ops_turn_latency fk_ops_turn_latency_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_turn_latency
    ADD CONSTRAINT fk_ops_turn_latency_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE SET NULL;


--
-- Name: ops_workload fk_ops_workload_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.ops_workload
    ADD CONSTRAINT fk_ops_workload_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE CASCADE;


--
-- Name: pipe_engine_snapshot fk_pipe_engine_snapshot_machine_id_bas_machine; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_engine_snapshot
    ADD CONSTRAINT fk_pipe_engine_snapshot_machine_id_bas_machine FOREIGN KEY (machine_id) REFERENCES public.bas_machine(machine_id) ON DELETE CASCADE;


--
-- Name: pipe_pipeline_model fk_pipe_pipeline_model_model_id_mdl_card; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline_model
    ADD CONSTRAINT fk_pipe_pipeline_model_model_id_mdl_card FOREIGN KEY (model_id) REFERENCES public.mdl_card(model_id) ON DELETE SET NULL;


--
-- Name: pipe_pipeline_model fk_pipe_pipeline_model_pipeline_id_pipe_pipeline; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline_model
    ADD CONSTRAINT fk_pipe_pipeline_model_pipeline_id_pipe_pipeline FOREIGN KEY (pipeline_id) REFERENCES public.pipe_pipeline(id) ON DELETE CASCADE;


--
-- Name: pipe_pipeline_service fk_pipe_pipeline_service_pipeline_id_pipe_pipeline; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline_service
    ADD CONSTRAINT fk_pipe_pipeline_service_pipeline_id_pipe_pipeline FOREIGN KEY (pipeline_id) REFERENCES public.pipe_pipeline(id) ON DELETE CASCADE;


--
-- Name: pipe_pipeline_service fk_pipe_pipeline_service_service_id_mdl_service; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.pipe_pipeline_service
    ADD CONSTRAINT fk_pipe_pipeline_service_service_id_mdl_service FOREIGN KEY (service_id) REFERENCES public.mdl_service(service_id) ON DELETE SET NULL;


--
-- Name: sess_record fk_sess_record_instance_id_bas_instance; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.sess_record
    ADD CONSTRAINT fk_sess_record_instance_id_bas_instance FOREIGN KEY (instance_id) REFERENCES public.bas_instance(instance_id) ON DELETE SET NULL;


--
-- Name: sess_record fk_sess_record_user_id_bas_user; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.sess_record
    ADD CONSTRAINT fk_sess_record_user_id_bas_user FOREIGN KEY (user_id) REFERENCES public.bas_user(username) ON DELETE SET NULL;


--
-- Name: sess_clip param_session_clip_session_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.sess_clip
    ADD CONSTRAINT param_session_clip_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.sess_record(id) ON DELETE CASCADE;


--
-- Name: sess_message param_session_message_session_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: ai-user
--

ALTER TABLE ONLY public.sess_message
    ADD CONSTRAINT param_session_message_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.sess_record(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

\unrestrict nI43hHUd7wVW7v7jdwUaMFvZdH5Av4BvsJSq5MylH6aDqT1KEA9YYeXGVSQvzhk

