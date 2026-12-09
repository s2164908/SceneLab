// ShadowProbe: the owned per-pixel shadow probe of the probe renderer (S3-B30; 05 §11.1).
//
// Drawn by the probe renderer's RenderObjects features (Material override mode) from a beauty
// camera's pose, it writes, for the surface the camera sees:
//   R = MainLightRealtimeShadow(TransformWorldToShadowCoord(positionWS))  1 lit, 0 fully shadowed
//   G = GetMainLightShadowFade(positionWS)  0 full realtime shadow, 1 faded at or beyond Max Distance
//   B = ComputeCascadeIndex(positionWS) / 4
//   A = _SupportMask: 1 on the Support layer's feature, 0 on every other layer's
// A pixel is shadowed when lerp(R, 1, G) < 0.5, which applies the distance fade as the beauty render
// does. Screen-space shadows are never used (the probe reads the shadow map directly). The target is
// a linear float texture, so the values are not colour-converted.
Shader "Hidden/SceneLabV2/ShadowProbe"
{
    Properties
    {
        _SupportMask ("Support mask (A)", Float) = 0
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" "RenderPipeline" = "UniversalPipeline" "Queue" = "Geometry" }
        Pass
        {
            Name "ShadowProbe"
            Tags { "LightMode" = "SRPDefaultUnlit" }
            ZWrite On
            ZTest LEqual
            Cull Back
            Blend Off

            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"

            CBUFFER_START(UnityPerMaterial)
                float _SupportMask;
            CBUFFER_END

            struct Attributes
            {
                float4 positionOS : POSITION;
            };

            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
            };

            Varyings Vert(Attributes input)
            {
                Varyings output;
                VertexPositionInputs positions = GetVertexPositionInputs(input.positionOS.xyz);
                output.positionCS = positions.positionCS;
                output.positionWS = positions.positionWS;
                return output;
            }

            float4 Frag(Varyings input) : SV_Target
            {
                float4 shadowCoord = TransformWorldToShadowCoord(input.positionWS);
                float shadow = MainLightRealtimeShadow(shadowCoord);
                float fade = GetMainLightShadowFade(input.positionWS);
                #if defined(_MAIN_LIGHT_SHADOWS_CASCADE)
                    float cascade = ComputeCascadeIndex(input.positionWS);
                #else
                    float cascade = 0.0;
                #endif
                return float4(shadow, fade, cascade / 4.0, _SupportMask);
            }
            ENDHLSL
        }
    }
    Fallback Off
}
