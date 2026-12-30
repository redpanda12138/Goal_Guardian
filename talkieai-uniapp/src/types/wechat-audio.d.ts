// WeChat-specific option is not exposed by the cross-platform UniApp wrapper.
declare const wx: {
  createInnerAudioContext(options: { useWebAudioImplement: boolean }): ReturnType<typeof uni.createInnerAudioContext>;
};
