<template>
    <view class="menu-container">
        <view @tap="handlePrompt" class="menu-item">
            <image class="menu-icon" src="/static/icon_prompt.png"></image>
            <view class="menu-text">
                Hint
            </view>
        </view>
        <view @tap="handleTranslate" class="menu-item">
            <image class="menu-icon" src="/static/icon_translate.png"></image>
            <view class="menu-text">
                Translate
            </view>
        </view>
        <PromptPopup ref="promotPopupRef"></PromptPopup>
        <TranslationPopup ref="translationPopupRef"></TranslationPopup>
    </view>
</template>
<script setup lang="ts">
import { ref } from 'vue';
import PromptPopup from './PromptPopup.vue';
import TranslationPopup from './TranslationPopup.vue';

const latestMessageId = ref<string>(''); // Set the appropriate default value
const promotPopupRef = ref<InstanceType<typeof PromptPopup> | null>(null);
const translationPopupRef = ref<InstanceType<typeof TranslationPopup> | null>(null);

const props = defineProps<{
    sessionId?: string;
}>()

const handlePrompt = () => {
    if (!props.sessionId) return;
    promotPopupRef.value?.open(props.sessionId);
};

const handleTranslate = () => {
    if (!props.sessionId) return;
    translationPopupRef.value?.open(props.sessionId);
};
</script>
<style scoped lang="less">
.menu-container {
    display: flex;
    padding: 18rpx 32rpx 10rpx;
    background-color: rgba(250, 246, 255, 0.98);
    border-bottom: 1rpx solid rgba(124, 92, 191, 0.08);

    .menu-item {
        background-color: rgba(255, 255, 255, 0.72);
        border-radius: 14rpx;
        display: flex;
        align-items: center;
        padding: 9rpx 18rpx;
		margin-left: 36rpx;

		&:first-child {
		  margin-left: 0;	
		}

        .menu-icon {
            width: 32rpx;
            height: 32rpx;
        }

        .menu-text {
            margin-left: 14rpx;
        }
    }
}
</style>
